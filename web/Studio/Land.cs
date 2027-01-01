using System.Globalization;
using System.Text.Json;

namespace ColomboFolk.Studio;

/// <summary>A landmark's own parcel.</summary>
public sealed record KeptParcel(string Name, double[][] Outline);

/// <summary>Land with streets, water, railway or open green all around it. Id says where it is. Outline
/// is the outside, then any holes. Parcels start with their front. All in metres from the map origin.</summary>
public sealed record Plot(
    string Id, double[] At, double Area, double[][][] Outline, IReadOnlyList<KeptParcel> Kept, string? District, double[]? Cut, IReadOnlyList<double[][]> Parcels);

/// <summary>A boundary on the map that a district can start from, as [lat, lon].</summary>
public sealed record Suggestion(string Name, double[][] Outline);

/// <summary>The land as divided by scripts/generate-land.py. Labels say where the name of each district fits.</summary>
public sealed record Land(
    IReadOnlyDictionary<string, double[]> Labels, IReadOnlyList<Plot> Plots, IReadOnlyList<Suggestion> Suggested)
{
    private Dictionary<string, Plot> _byId = [];

    /// <summary>Changes whenever the land does.</summary>
    public string Version { get; private init; } = "";

    public Plot? Find(string id) => _byId.GetValueOrDefault(id);

    public static Land Load(string path, DateTime written)
    {
        using var file = File.OpenRead(path);
        var land = JsonSerializer.Deserialize<Land>(file, JsonSerializerOptions.Web) ?? throw new InvalidDataException($"{path} is empty. Run scripts/generate-land.py.");
        return land with { Version = written.Ticks.ToString("x", CultureInfo.InvariantCulture), _byId = land.Plots.ToDictionary(p => p.Id) };
    }

    /// <summary>What the browser needs to draw it. Plots refer to the districts by number.</summary>
    public byte[] ToDrawing(LandPlan plan)
    {
        var number = plan.Districts.Select((d, i) => (d.Slug, i)).ToDictionary(d => d.Slug, d => d.i);
        return JsonSerializer.SerializeToUtf8Bytes(Plots.Select(p => new
        {
            p.Id, District = p.District is { } slug && number.TryGetValue(slug, out var i) ? i : -1, p.Outline, p.Kept, p.Parcels,
        }), JsonSerializerOptions.Web);
    }
}
