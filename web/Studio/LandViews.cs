using System.Globalization;
using System.Text.Json;
using ColomboFolk.Rendering;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

/// <summary>What is known about some land, in words.</summary>
public static class LandFacts
{
    public static string Of(IReadOnlyCollection<Plot> plots)
    {
        if (plots.Count == 0) return "No plots.";
        var parcels = plots.Sum(p => p.Parcels.Count);
        var land = $"{Count(plots.Count, "plot")}, {Area(plots.Sum(p => p.Area))}";
        if (parcels == 0) return $"{land}. Not divided into parcels.";
        var divided = plots.Sum(p => p.Parcels.Sum(AreaOf));
        return $"{land}. {Count(parcels, "parcel")}, {Area(divided / parcels)} on average, on {Math.Round(100 * divided / plots.Sum(p => p.Area))}% of the land.";
    }

    public static string Count(int number, string thing) => $"{number.ToString("N0", CultureInfo.InvariantCulture)} {thing}{(number == 1 ? "" : "s")}";

    public static string Area(double metres) => metres < 10_000
        ? string.Create(CultureInfo.InvariantCulture, $"{metres:N0} m²")
        : string.Create(CultureInfo.InvariantCulture, $"{metres / 10_000:N1} hectares");

    private static double AreaOf(double[][] outline) => Outline.Area([.. outline.Select(c => new Ground(c[0], c[1]))]);
}

/// <summary>Missing: nothing has been measured yet.</summary>
public sealed record DistrictList(bool Missing, string Facts, IReadOnlyList<Link> Districts)
{
    public static DistrictList From(LandOffice office)
    {
        if (office.Land is not { } land) return new(true, "", []);
        var of = land.Plots.ToLookup(p => p.District);
        return new(false, LandFacts.Of(land.Plots), [.. office.Plan.Districts.OrderBy(d => d.Name).Select(d =>
        {
            var (plots, parcels) = (of[d.Slug].Count(), of[d.Slug].Sum(p => p.Parcels.Count));
            return new Link(d.Name, $"/studio/land/{d.Slug}", parcels == 0 ? LandFacts.Count(plots, "plot") : LandFacts.Count(parcels, "parcel"));
        })]);
    }
}

/// <summary>The form for one district. Href is empty for one that has not been saved yet; Suggested are
/// the boundaries on the map that it can start from.</summary>
public sealed record DistrictPanel(
    string Heading, string Action, string Href, string Slug, DistrictForm Form, string Facts, bool Divided, IReadOnlyList<string> Problems, IReadOnlyList<Link> Suggested, IReadOnlyList<Suburb> Suburbs)
{
    public static DistrictPanel New(DistrictForm form, LandOffice office, IReadOnlyList<string>? problems = null) => new(
        "New district", "/studio/land", "", "", form, "", false, problems ?? [],
        [.. (office.Land?.Suggested ?? []).Where(s => office.Plan.Find(District.SlugOf(s.Name)) is null).Select(s => new Link(s.Name, $"/studio/land/new?from={Uri.EscapeDataString(s.Name)}"))], []);

    public static DistrictPanel Of(District district, DistrictForm form, LandOffice office, WorldMap world, IReadOnlyList<string>? problems = null) => new(
        district.Name, $"/studio/land/{district.Slug}", $"/studio/land/{district.Slug}", district.Slug, form,
        LandFacts.Of([.. (office.Land?.Plots ?? []).Where(p => p.District == district.Slug)]), district.Parcels is not null, problems ?? [], [],
        [.. world.Suburbs.Where(s => s.District == district.Slug).OrderBy(s => s.Name, StringComparer.Ordinal)]);
}

public sealed record PlotChoice(string Value, string Text, bool Chosen);

public sealed record PlotPanel(
    string Id, string Facts, Link? District, IReadOnlyList<string> Landmarks, IReadOnlyList<PlotChoice> Choices, string Front, string Depth, string? Problem)
{
    public static PlotPanel Of(Plot plot, LandOffice office, string? problem = null, string? choice = null, string? front = null, string? depth = null)
    {
        var (plan, district) = (office.Plan, office.Plan.Find(plot.District));
        var exception = plan.Plots.TryGetValue(plot.Id, out var own);
        choice ??= !exception ? "district" : own is null ? "open" : "own";
        var size = own ?? district?.Parcels ?? new(10, 25);
        var rest = district is null ? "No parcels until it is in a district"
            : district.Parcels is { } parcels ? $"Like the rest of {district.Name}, {parcels.Text}" : $"Like the rest of {district.Name}, not divided";
        return new(plot.Id,
            $"{LandFacts.Area(plot.Area)}. " + (plot.Parcels.Count == 0 ? "No parcels." : $"{LandFacts.Count(plot.Parcels.Count, "parcel")}."),
            district is null ? null : new(district.Name, $"/studio/land/{district.Slug}"),
            [.. plot.Kept.Select(k => k.Name).Distinct()],
            [new("district", rest, choice == "district"), new("own", "Parcels of its own size", choice == "own"), new("open", "Keep it open, without parcels", choice == "open")],
            front ?? size.Front.ToString("0.#", CultureInfo.InvariantCulture), depth ?? size.Depth.ToString("0.#", CultureInfo.InvariantCulture), problem);
    }
}

/// <summary>A name on the map. X and Y are metres east and south of the map origin.</summary>
public sealed record LandLabel(string Text, string Href, double X, double Y, string Colour);

/// <summary>What the map-ground component needs to load tiles: the address of each by "column-row".</summary>
public sealed record LevelView(double Size, double Until, IReadOnlyDictionary<string, string> Tiles)
{
    public static LevelView From(TileLevel level, int number, Assets assets) => new(
        level.Size, level.Until, level.Tiles.ToDictionary(t => t, t => assets.Url($"/map/{number}/{t}.svg")));
}

/// <summary>The map seen from straight above. Its units are metres, Y pointing south.</summary>
public sealed record LandMapView(
    string Bounds, double OriginE, double OriginN, string Start, double Closest, double Farthest, string Levels, string Overview, string Minimap,
    string Plots, string Colours, IReadOnlyList<LandLabel> Districts, IReadOnlyList<LandLabel> Landmarks, IReadOnlyList<LandLabel> Suburbs, string PanelTemplate, object? Panel)
{
    public static LandMapView From(LandOffice office, WorldMap world, StartView start, ZoomLimits zoom, Assets assets, string panelView, object? panel)
    {
        var (land, plan) = (office.Land, office.Plan);
        var colours = plan.Districts.Select((_, i) => ColourOf(i)).ToList();
        var at = world.Projection.ToGround(start.Lat, start.Lon);
        var named = plan.Districts.Select(d => d.Name).ToHashSet(StringComparer.OrdinalIgnoreCase);
        return new(
            Numbers(world.Bounds), world.OriginE, world.OriginN,
            Numbers(at.East, -at.North, Math.Max(start.Width, 1500)), zoom.Closest, zoom.Farthest,
            JsonSerializer.Serialize(world.Levels.Select((level, n) => LevelView.From(level, n, assets)), JsonSerializerOptions.Web),
            assets.Url("/map/0/0-0.svg"), assets.Url("/map/mini.svg"),
            land is null ? "" : $"/studio/land/plots?v={land.Version}", string.Join(' ', colours),
            [.. plan.Districts.Select((d, i) => (d, i)).Where(x => land?.Labels.ContainsKey(x.d.Slug) is true)
                .Select(x => new LandLabel(x.d.Name, $"/studio/land/{x.d.Slug}", land!.Labels[x.d.Slug][0], -land.Labels[x.d.Slug][1], colours[x.i]))],
            [.. world.Places.Select(p => new LandLabel(p.Name, "", p.East, -p.North, ""))],
            [.. world.Suburbs.Where(s => !named.Contains(s.Name)).Select(s => new LandLabel(s.Name, "", s.East, -s.North, ""))],
            panelView, panel);
    }

    /// <summary>Districts next to each other in the list get colours far apart. Any number will do.</summary>
    private static string ColourOf(int number) => $"#{string.Concat(Rgb(number * 137.5 % 360).Select(v => v.ToString("x2")))}";

    private static IEnumerable<int> Rgb(double hue) => new[] { 0, 8, 4 }.Select(n =>
    {
        const double Strength = .62, Light = .55;
        var k = (n + hue / 30) % 12;
        return (int)Math.Round(255 * (Light - Strength * Math.Min(Light, 1 - Light) * Math.Max(-1, Math.Min(Math.Min(k - 3, 9 - k), 1))));
    });

    private static string Numbers(params double[] values) => string.Join(' ', values.Select(v => v.ToString("0.#", CultureInfo.InvariantCulture)));
}
