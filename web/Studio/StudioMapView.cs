using System.Globalization;
using System.Text.Json;
using ColomboFolk.Rendering;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

public enum StudioSection { Land, Density }

/// <summary>A name on the map. X and Y are metres east and south of the map origin.</summary>
public sealed record MapLabel(string Text, string Href, double X, double Y, string Colour);

/// <summary>What the map-ground component needs to load tiles: the address of each by "column-row".</summary>
public sealed record LevelView(double Size, double Until, IReadOnlyDictionary<string, string> Tiles)
{
    public static LevelView From(TileLevel level, int number, Assets assets) => new(
        level.Size, level.Until, level.Tiles.ToDictionary(t => t, t => assets.Url($"/map/{number}/{t}.svg")));
}

/// <summary>A box to tick under the small map, and whether it is at first.</summary>
public sealed record MapLayer(string Value, string Text, bool Shown);

/// <summary>The studio's map. Its units are metres, Y pointing south. Names are those that lead to a page of this
/// section. PlotHref is where the page of a plot is, without its id, or empty if tapping one does nothing.</summary>
public sealed record StudioMapView(
    string Section, string Bounds, double OriginE, double OriginN, string Start, double Closest, double Farthest, string Levels, string Overview, string Minimap,
    string Plots, string PlotHref, string Colours, IReadOnlyList<HeatCircle> Heat, IReadOnlyList<HeatStop> Gradient,
    IReadOnlyList<MapLabel> Names, IReadOnlyList<MapLabel> Landmarks, IReadOnlyList<MapLabel> Suburbs, IReadOnlyList<MapLayer> Layers, string PanelTemplate, object? Panel)
{
    public static StudioMapView From(
        StudioSection section, LandOffice office, IReadOnlyList<Hotspot> hotspots, WorldMap world, StartView start, ZoomLimits zoom, Assets assets, string panelView, object? panel)
    {
        var (land, plan, onLand) = (office.Land, office.Plan, section is StudioSection.Land);
        var colours = plan.Districts.Select((_, i) => ColourOf(i)).ToList();
        var at = world.Projection.ToGround(start.Lat, start.Lon);
        var named = plan.Districts.Select(d => d.Name).ToHashSet(StringComparer.OrdinalIgnoreCase);
        var heat = hotspots.Select(h => HeatCircle.From(h, world)).ToList();
        return new(
            section.ToString().ToLowerInvariant(), Numbers(world.Bounds), world.OriginE, world.OriginN,
            Numbers(at.East, -at.North, Math.Max(start.Width, 1500)), zoom.Closest, zoom.Farthest,
            JsonSerializer.Serialize(world.Levels.Select((level, n) => LevelView.From(level, n, assets)), JsonSerializerOptions.Web),
            assets.Url("/map/0/0-0.svg"), assets.Url("/map/mini.svg"),
            land is null ? "" : $"/studio/land/plots?v={land.Version}", onLand ? "/studio/land/plots/" : "", string.Join(' ', colours), heat, HeatCircle.Gradient,
            !onLand ? [.. hotspots.Zip(heat, (h, c) => new MapLabel(h.Name, $"/studio/density/{h.Slug}", c.X, c.Y, HeatCircle.Colour))]
                : [.. plan.Districts.Select((d, i) => (d, i)).Where(x => land?.Labels.ContainsKey(x.d.Slug) is true)
                .Select(x => new MapLabel(x.d.Name, $"/studio/land/{x.d.Slug}", land!.Labels[x.d.Slug][0], -land.Labels[x.d.Slug][1], colours[x.i]))],
            [.. world.Places.Select(p => new MapLabel(p.Name, "", p.East, -p.North, ""))],
            [.. world.Suburbs.Where(s => !named.Contains(s.Name)).Select(s => new MapLabel(s.Name, "", s.East, -s.North, ""))],
            [new("colours", "Districts", onLand), new("plots", "Plots", onLand), new("parcels", "Parcels", true), new("density", "Density", !onLand)],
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
