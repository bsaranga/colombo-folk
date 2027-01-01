using System.Globalization;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.RegularExpressions;
using ColomboFolk.World;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Studio;

/// <summary>A place the first buildings gather around. Peak is the chance, 0 to 1, that a parcel in the middle
/// starts with a building. Away from the middle it falls off the same way in every direction, as a normal
/// (Gaussian) distribution with Spread as its standard deviation in metres. At is [lat, lon].</summary>
public sealed record Hotspot(string Slug, string Name, double[] At, double Spread, double Peak)
{
    /// <summary>How many times its spread a hotspot reaches, as drawn. Beyond that hardly anything is left.</summary>
    public const double Reach = 3;

    public double ChanceAt(double metres) => Peak * Share(metres / Spread);

    /// <summary>How much of the peak is left this many spreads from the middle.</summary>
    public static double Share(double spreads) => Math.Exp(-spreads * spreads / 2);
}

/// <summary>Keeps the hotspots in data/hotspots.json.</summary>
public sealed class HotspotStore(IWebHostEnvironment env, IOptions<StudioOptions> options)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };
    private readonly string _path = Path.GetFullPath(options.Value.Hotspots, env.ContentRootPath);
    private readonly Lock _lock = new();

    public IReadOnlyList<Hotspot> All => File.Exists(_path) ? JsonSerializer.Deserialize<List<Hotspot>>(File.ReadAllText(_path), Json) ?? [] : [];

    public Hotspot? Find(string slug) => All.FirstOrDefault(h => h.Slug == slug);

    public void Save(Hotspot hotspot) => Change(all => all.Any(h => h.Slug == hotspot.Slug) ? all.Select(h => h.Slug == hotspot.Slug ? hotspot : h) : all.Append(hotspot));

    public void Delete(string slug) => Change(all => all.Where(h => h.Slug != slug));

    /// <summary>The chance that a parcel here starts with a building. Hotspots that overlap each get their try,
    /// so together they make one more likely but never certain.</summary>
    public static double ChanceAt(IReadOnlyList<(Hotspot Hotspot, Ground Middle)> hotspots, Ground here) =>
        1 - hotspots.Aggregate(1.0, (none, h) => none * (1 - h.Hotspot.ChanceAt(double.Hypot(here.East - h.Middle.East, here.North - h.Middle.North))));

    private void Change(Func<IReadOnlyList<Hotspot>, IEnumerable<Hotspot>> change)
    {
        // One line for each, so that changes are easy to read in git.
        lock (_lock) SafeFile.Write(_path, $"[{string.Join(',', change(All).Select(h => "\n  " + JsonSerializer.Serialize(h, Json)))}\n]\n");
    }
}

/// <summary>What was typed and drawn about a hotspot, kept as text so that it can be shown again with what is
/// wrong with it. At is "lat lon", Peak a percentage.</summary>
public sealed record HotspotForm(string Name, string At, string Spread, string Peak)
{
    public static readonly HotspotForm Empty = new("", "", "250", "80");

    public static HotspotForm From(Hotspot h) => new(h.Name, TextOf(h.At[0], h.At[1]), Number(h.Spread), Number(h.Peak * 100));

    public static HotspotForm Around(string name, double lat, double lon) => Empty with { Name = name, At = TextOf(lat, lon) };

    public static HotspotForm From(IFormCollection form)
    {
        string Line(string key) => Regex.Replace(form[key].ToString(), @"\s+", " ").Trim();
        return new(Line("name"), Line("at"), Line("spread"), Line("peak"));
    }

    /// <summary>The hotspot, or what has to be put right first. slug: of the one being changed.</summary>
    public (Hotspot? Hotspot, IReadOnlyList<string> Problems) Check(string? slug, WorldMap world)
    {
        var problems = new List<string>();
        if (Name.Length is 0 or > 60 || District.SlugOf(Name).Length == 0) problems.Add("Give it a name of at most 60 characters.");
        var at = Outline.Parse(At) is [var middle] ? middle : default;
        if (at == default) problems.Add("Tap the map where the middle is.");
        else if (!world.Contains(at.Lat, at.Lon)) problems.Add("The middle has to be on the map.");
        if (!double.TryParse(Spread, CultureInfo.InvariantCulture, out var spread) || spread is not (>= 10 and <= 3000)) problems.Add("The spread must be from 10 to 3,000 metres.");
        if (!double.TryParse(Peak, CultureInfo.InvariantCulture, out var peak) || peak is not (>= 1 and <= 100)) problems.Add("The peak density must be from 1 to 100%.");
        return problems.Count > 0 ? (null, problems)
            : (new(slug ?? District.SlugOf(Name), Name, [Math.Round(at.Lat, 6), Math.Round(at.Lon, 6)], Math.Round(spread, 1), Math.Round(peak / 100, 3)), problems);
    }

    private static string TextOf(double lat, double lon) => string.Create(CultureInfo.InvariantCulture, $"{lat:F6} {lon:F6}");
    private static string Number(double value) => value.ToString("0.#", CultureInfo.InvariantCulture);
}
