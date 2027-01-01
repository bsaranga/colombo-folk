using System.Globalization;
using ColomboFolk.Buildings;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

public sealed record HotspotList(string Facts, IReadOnlyList<Link> Hotspots)
{
    public static HotspotList From(HotspotStore store, LandOffice office, WorldMap world)
    {
        var all = store.All;
        var parcels = (office.Land?.Plots ?? []).SelectMany(p => p.Parcels).ToList();
        var middles = all.Select(h => (h, world.Projection.ToGround(h.At[0], h.At[1]))).ToList();
        var expected = parcels.Sum(p => HotspotStore.ChanceAt(middles, new(p.Average(c => c[0]), p.Average(c => c[1]))));
        var facts = all.Count == 0 ? "No hotspots yet."
            : parcels.Count == 0 ? "Buildings go on parcels, and the land has none yet. Divide a district to see how many will start with one."
            : $"About {expected.ToString("N0", CultureInfo.InvariantCulture)} of the {LandFacts.Count(parcels.Count, "parcel")} start with a building.";
        return new(facts, [.. all.OrderBy(h => h.Name, StringComparer.Ordinal).Select(h =>
            new Link(h.Name, $"{DensityEndpoints.Root}/{h.Slug}", string.Create(CultureInfo.InvariantCulture, $"{h.Peak * 100:0.#}% in the middle, spread {h.Spread:0.#} m")))]);
    }
}

/// <summary>The form for one hotspot. Href is empty for one that has not been saved yet; Places are those it can start from.</summary>
public sealed record HotspotPanel(string Heading, string Action, string Href, string Slug, HotspotForm Form, IReadOnlyList<string> Problems, IReadOnlyList<Link> Places)
{
    public double Reach => Hotspot.Reach;

    public static HotspotPanel New(HotspotForm form, HotspotStore store, WorldMap world, BuildingCatalog buildings, IReadOnlyList<string>? problems = null)
    {
        var taken = store.All.Select(h => h.Slug).ToHashSet();
        return new("New hotspot", DensityEndpoints.Root, "", "", form, problems ?? [],
            [.. world.Places.Select(p => (p.Slug, p.Name)).Concat(buildings.All.Select(b => (b.Slug, b.Name))).Where(p => !taken.Contains(District.SlugOf(p.Name)))
                .OrderBy(p => p.Name, StringComparer.Ordinal).Select(p => new Link(p.Name, $"{DensityEndpoints.Root}/new?from={p.Slug}"))]);
    }

    public static HotspotPanel Of(Hotspot hotspot, HotspotForm form, IReadOnlyList<string>? problems = null) =>
        new(hotspot.Name, $"{DensityEndpoints.Root}/{hotspot.Slug}", $"{DensityEndpoints.Root}/{hotspot.Slug}", hotspot.Slug, form, problems ?? [], []);
}

/// <summary>A hotspot on the map: a circle in metres, filled with the heat gradient, and as see-through as its
/// peak says. Circles of one colour laid over each other add up exactly like the chances in HotspotStore.ChanceAt.</summary>
public sealed record HeatCircle(string Slug, double X, double Y, double Radius, double Peak)
{
    public const string Colour = "#c8310c";

    public static HeatCircle From(Hotspot h, WorldMap world)
    {
        var at = world.Projection.ToGround(h.At[0], h.At[1]);
        return new(h.Slug, Math.Round(at.East, 1), Math.Round(-at.North, 1), Hotspot.Reach * h.Spread, h.Peak);
    }

    /// <summary>The gradient, from the middle to the edge: where, and how much of the peak is left.</summary>
    public static readonly IReadOnlyList<HeatStop> Gradient =
        [.. Enumerable.Range(0, 13).Select(i => new HeatStop(Math.Round(i / 12.0, 4), i == 12 ? 0 : Math.Round(Hotspot.Share(i / 12.0 * Hotspot.Reach), 4)))];
}

public sealed record HeatStop(double Offset, double Share);
