using System.ComponentModel;
using System.Globalization;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using ColomboFolk.World;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Studio;

/// <summary>How land is divided: metres along the street, metres back from it, and a number
/// that gives another division of the same size.</summary>
public sealed record ParcelSize(double Front, double Depth, int Seed = 1)
{
    [JsonIgnore] public string Text => string.Create(CultureInfo.InvariantCulture, $"{Front:0.#} × {Depth:0.#} m");

    /// <summary>Null if these are not sizes that parcels can have.</summary>
    public static ParcelSize? Parse(string front, string depth, int seed) =>
        double.TryParse(front, CultureInfo.InvariantCulture, out var f) && double.TryParse(depth, CultureInfo.InvariantCulture, out var d)
        && f is >= 4 and <= 100 && d is >= 6 and <= 150 ? new(f, d, seed) : null;
}

/// <summary>A part of the city with a name. Outline is a rough line round it, as [lat, lon]; the plots
/// that lie mostly inside belong to it. Without Parcels its land is not divided.</summary>
public sealed record District(string Slug, string Name, string About, IReadOnlyList<double[]> Outline, ParcelSize? Parcels)
{
    public static string SlugOf(string name)
    {
        var plain = new StringBuilder();
        foreach (var c in name.Normalize(NormalizationForm.FormD).ToLowerInvariant().Replace("'", "").Replace("’", ""))
            if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark) plain.Append(c is >= 'a' and <= 'z' or >= '0' and <= '9' ? c : '-');
        return Regex.Replace(plain.ToString(), "-+", "-").Trim('-');
    }
}

/// <summary>What has been decided about the land. Plots are the exceptions: those with a size
/// of their own, or null to stay open.</summary>
public sealed record LandPlan(IReadOnlyList<District> Districts, IReadOnlyDictionary<string, ParcelSize?> Plots)
{
    public static readonly LandPlan Empty = new([], new Dictionary<string, ParcelSize?>());

    public District? Find(string? slug) => Districts.FirstOrDefault(d => d.Slug == slug);

    public LandPlan With(District district) => this with
    {
        Districts = Find(district.Slug) is null ? [.. Districts, district] : [.. Districts.Select(d => d.Slug == district.Slug ? district : d)],
    };

    public LandPlan Without(string slug) => this with { Districts = [.. Districts.Where(d => d.Slug != slug)] };

    public LandPlan With(string plot, ParcelSize? size) =>
        this with { Plots = new SortedDictionary<string, ParcelSize?>(Plots.ToDictionary(), StringComparer.Ordinal) { [plot] = size } };

    public LandPlan WithoutPlot(string plot) => this with { Plots = Plots.Where(p => p.Key != plot).ToDictionary() };
}

/// <summary>Keeps the plan in data/districts.json, and has the land divided again when it changes.</summary>
public sealed class LandOffice(IWebHostEnvironment env, IOptions<StudioOptions> options, Scripts scripts)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };
    private readonly string _plan = Path.GetFullPath(options.Value.Districts, env.ContentRootPath), _land = Path.GetFullPath(options.Value.Land, env.ContentRootPath);
    private readonly SemaphoreSlim _one = new(1);
    private readonly Lock _lock = new();
    private (DateTime Read, Land? Land) _known;

    public LandPlan Plan => File.Exists(_plan) ? JsonSerializer.Deserialize<LandPlan>(File.ReadAllText(_plan), Json) ?? LandPlan.Empty : LandPlan.Empty;

    /// <summary>The land as last divided, or null if scripts/generate-land.py has never run.</summary>
    public Land? Land
    {
        get
        {
            lock (_lock)
            {
                if (!File.Exists(_land)) return null;
                var now = File.GetLastWriteTimeUtc(_land);
                if (_known.Land is null || _known.Read != now) _known = (now, Studio.Land.Load(_land, now));
                return _known.Land;
            }
        }
    }

    /// <summary>Changes the plan and divides the land to match. Returns what went wrong, in which case
    /// nothing has changed, or null.</summary>
    public async Task<string?> ChangeAsync(Func<LandPlan, LandPlan> change, CancellationToken stop)
    {
        await _one.WaitAsync(stop);
        try
        {
            var before = File.Exists(_plan) ? await File.ReadAllTextAsync(_plan, stop) : null;
            Write(ToText(change(Plan)));
            // Not stopped when the browser goes away: the plan and the land have to match.
            string? error;
            try
            {
                error = await scripts.RunAsync(options.Value.LandScript, ["--parcels", "--districts", _plan, "--land", _land], CancellationToken.None);
            }
            catch (Win32Exception e)
            {
                error = e.Message;      // Python is not installed, for example
            }
            if (error is null) return null;
            if (before is null) File.Delete(_plan); else Write(before);
            return $"The land could not be divided. {error}";
        }
        finally
        {
            _one.Release();
        }
    }

    private void Write(string text)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(_plan)!);
        File.WriteAllText(_plan + ".new", text);
        File.Move(_plan + ".new", _plan, overwrite: true);
    }

    /// <summary>One line for each district and plot, so that changes are easy to read in git.</summary>
    private static string ToText(LandPlan plan)
    {
        var text = new StringBuilder("{\n \"districts\": [");
        text.AppendJoin(',', plan.Districts.Select(d => "\n  " + JsonSerializer.Serialize(d, Json)));
        text.Append("\n ],\n \"plots\": {");
        text.AppendJoin(',', plan.Plots.Select(p => $"\n  {JsonSerializer.Serialize(p.Key, Json)}: {JsonSerializer.Serialize(p.Value, Json)}"));
        return text.Append("\n }\n}\n").ToString();
    }
}

/// <summary>What was typed and drawn about a district, kept as text so that it can be shown again with what is wrong with it.</summary>
public sealed record DistrictForm(string Name, string About, string Corners, string Front, string Depth)
{
    public static readonly DistrictForm Empty = new("", "", "", "10", "25");

    public static DistrictForm From(District d) => new(d.Name, d.About, TextOf(d.Outline),
        Number(d.Parcels?.Front ?? 10), Number(d.Parcels?.Depth ?? 25));

    public static DistrictForm From(Suggestion s) => Empty with { Name = s.Name, Corners = TextOf(s.Outline) };

    public static DistrictForm From(IFormCollection form)
    {
        string Line(string key) => Regex.Replace(form[key].ToString(), @"\s+", " ").Trim();
        return new(Line("name"), Line("about"), Line("corners"), Line("front"), Line("depth"));
    }

    /// <summary>The district, or what has to be put right first. then: the button that was pressed.</summary>
    public (District? District, IReadOnlyList<string> Problems) Check(District? old, string then, WorldMap world)
    {
        var problems = new List<string>();
        if (Name.Length is 0 or > 60 || District.SlugOf(Name).Length == 0) problems.Add("Give it a name of at most 60 characters.");
        if (About.Length > 2000) problems.Add($"Describe it in at most 2,000 characters; this is {About.Length:N0}.");
        var corners = Outline.Parse(Corners) ?? [];
        if (OutlineProblem(corners, world) is { } problem) problems.Add(problem);
        var parcels = then switch
        {
            "divide" => ParcelSize.Parse(Front, Depth, old?.Parcels?.Seed ?? 1),
            "again" => ParcelSize.Parse(Front, Depth, (old?.Parcels?.Seed ?? 0) + 1),
            "clear" => null,
            _ => old?.Parcels,
        };
        if (then is "divide" or "again" && parcels is null) problems.Add("Parcels are 4 to 100 metres wide and 6 to 150 metres deep.");
        return problems.Count > 0 ? (null, problems)
            : (new(old?.Slug ?? District.SlugOf(Name), Name, About, [.. corners.Select(c => new[] { Math.Round(c.Lat, 6), Math.Round(c.Lon, 6) })], parcels), problems);
    }

    private static string? OutlineProblem(IReadOnlyList<(double Lat, double Lon)> corners, WorldMap world)
    {
        if (corners.Count < 3) return "Draw a line round the district on the map.";
        if (corners.Count > 300) return "The line can have at most 300 corners.";
        if (corners.Any(c => c.Lat is < 6 or > 8 || c.Lon is < 79 or > 81)) return "The district has to be in Colombo.";
        var points = corners.Select(c => world.Projection.ToGround(c.Lat, c.Lon)).ToList();
        return Outline.CrossesItself(points) ? "The line round the district crosses itself."
            : Outline.Area(points) < 1000 ? "The district has to cover at least 1,000 square metres." : null;
    }

    private static string TextOf(IReadOnlyList<double[]> outline) => string.Join(", ", outline.Select(c => string.Create(CultureInfo.InvariantCulture, $"{c[0]:F6} {c[1]:F6}")));
    private static string Number(double value) => value.ToString("0.#", CultureInfo.InvariantCulture);
}
