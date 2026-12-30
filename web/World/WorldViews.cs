using System.Globalization;
using System.Text.Json;
using ColomboFolk.Buildings;
using ColomboFolk.Rendering;
using ColomboFolk.Studio;

namespace ColomboFolk.World;

// What the templates see. Links and wording are decided here, so a template never
// works out for itself what the player may do next.

public sealed record Link(string Text, string Href, string? Note = null)
{
    public static Link To(Place place, string? note = null) => new(place.Name, $"/places/{place.Slug}", note);
    public static Link To(Building building, string? note = null) => new(building.Name, $"/buildings/{building.Slug}", note);
}

public sealed record PanelView(string View, object? Panel);

public sealed record PlaceList(IReadOnlyList<Link> Places, IReadOnlyList<Link> Buildings)
{
    public static PlaceList From(WorldMap world, BuildingCatalog buildings) => new(
        [.. world.Places.OrderBy(p => p.Name).Select(p => Link.To(p, p.About))],
        [.. buildings.All.OrderBy(b => b.Name).Select(b => Link.To(b, b.About))]);
}

public sealed record PlaceCard(string Href, string Name, string About, string Position, IReadOnlyList<Link> Nearby)
{
    public static PlaceCard From(Place p, WorldMap world) =>
        From(Link.To(p), p.About, p.Lat, p.Lon, p.Ground, world);

    public static PlaceCard From(Building b, WorldMap world) =>
        From(Link.To(b), b.About, b.Lat, b.Lon, world.Projection.ToGround(b.Lat, b.Lon), world);

    private static PlaceCard From(Link link, string about, double lat, double lon, Ground at, WorldMap world) => new(
        link.Href, link.Text, about,
        string.Create(CultureInfo.InvariantCulture, $"{lat:F5}° N, {lon:F5}° E"),
        [.. world.Nearest(at, 3).Select(n => Link.To(n.Place, Distance(n.Metres)))]);

    private static string Distance(double metres) => metres < 950
        ? string.Create(CultureInfo.InvariantCulture, $"{Math.Round(metres / 50) * 50:F0} m")
        : string.Create(CultureInfo.InvariantCulture, $"{metres / 1000:F1} km");
}

/// <summary>One landmark on the map. The ring is a circle on the ground, which the
/// projection turns into an ellipse.</summary>
public sealed record Marker(string Name, string Href, bool Selected, string Style, double RingX, double RingY,
    IReadOnlyList<PictureView> Pictures, string Block, double X, double Y)
{
    public static Marker From(PlacedPlace p, Place place, Side side, BuildingCatalog catalog, Assets assets, string path) => new(
        place.Name, Link.To(place).Href, Link.To(place).Href == path,
        string.Create(CultureInfo.InvariantCulture, $"--x:{p.X}px;--y:{p.Y}px;--grow:{p.Grow};--drop:{p.Drop}"),
        Math.Round(p.Radius * Math.Sqrt(2) * Ground.Across, 1), Math.Round(p.Radius * Math.Sqrt(2) * Ground.Up, 1),
        [.. p.Pictures.Select(i => PictureView.From(side, i.Sprite, catalog.Sprites[side.Name()][i.Sprite], i.X, i.Y, assets))], p.Block, p.X, p.Y);

    /// <summary>A landmark made in the studio. It grows as the map zooms out, like the others.</summary>
    public static Marker From(Building b, Side side, BuildingCatalog catalog, Projection projection, Assets assets, string path)
    {
        const double Smallest = 30;     // pixels
        var marker = BuildingMarker.From(b, side, catalog, projection, assets, Link.To(b).Href == path);
        var (x, y) = projection.ToGround(b.Lat, b.Lon).From(side).ToWorld();
        var plot = b.Plot!.Select(c => new Ground(c[0], c[1])).ToList();
        var drop = plot.Max(c => c.From(side).ToWorld().Y);
        var size = Math.Max(plot.Max(c => c.ToWorld().X) - plot.Min(c => c.ToWorld().X), marker.Picture?.Height ?? b.Height * Ground.Rise);
        var radius = Math.Max(plot.Max(c => double.Hypot(c.East, c.North)), 8);
        return new(b.Name, marker.Href, marker.Selected,
            string.Create(CultureInfo.InvariantCulture, $"--x:{x:F1}px;--y:{y:F1}px;--grow:{Smallest / size:F4};--drop:{drop:F0}"),
            Math.Round(radius * Math.Sqrt(2) * Ground.Across, 1), Math.Round(radius * Math.Sqrt(2) * Ground.Up, 1),
            marker.Picture is { } picture ? [picture] : [], marker.Picture is null ? $"<polygon class=\"block\" points=\"{marker.Plot}\"/>" : "",
            Math.Round(x, 1), Math.Round(y, 1));
    }
}

/// <summary>One button of the switch between the sides of the map.</summary>
public sealed record SideChoice(string Value, string Text, string Hint, bool Current)
{
    public static IReadOnlyList<SideChoice> All(Side current) =>
    [
        new(Side.Starboard.Name(), "Starboard", "See the city from the coast", current is Side.Starboard),
        new(Side.Larboard.Name(), "Larboard", "See the city from inland", current is Side.Larboard),
    ];
}

/// <summary>What the map-ground component needs to load tiles: the address of each by "column-row".</summary>
public sealed record LevelView(double Size, double Until, IReadOnlyDictionary<string, string> Tiles)
{
    public static LevelView From(TileLevel level, int number, Side side, Assets assets) => new(
        level.Size, level.Until, level.Tiles.ToDictionary(t => t, t => assets.Url($"/map/{side.Name()}/{number}/{t}.svg")));
}

public sealed record MapView(
    string Side, IReadOnlyList<SideChoice> Sides, string Overview, string Minimap,
    string Bounds, double OriginE, double OriginN, string Start, string Closest, double Farthest, string Levels,
    IReadOnlyList<Marker> Markers, IReadOnlyList<BuildingMarker> Buildings, IReadOnlyList<Suburb> Suburbs,
    bool Studio, IReadOnlyList<SlotMarker> Slots, string PanelTemplate, object? Panel)
{
    public static MapView From(
        Side side, WorldMap world, BuildingCatalog buildings, StartView start, ZoomLimits zoom, Assets assets,
        SlotStore? slots, string panelView, object? panel, string path)
    {
        var map = world.From(side);
        // Slots only show in the studio, and the open one is drawn by its form.
        var otherSlots = slots is not null && path.StartsWith("/studio") ? slots.All().Where(s => path != $"/studio/{s.Slug}") : [];
        return new(
            side.Name(), SideChoice.All(side), assets.Url($"/map/{side.Name()}/0/0-0.svg"), assets.Url($"/map/{side.Name()}/mini.svg"),
            string.Join(' ', map.Bounds.Select(b => b.ToString(CultureInfo.InvariantCulture))),
            world.OriginE, world.OriginN,
            StartAt(world, side, start), Units(StartView.ToMapWidth(zoom.Closest)), zoom.Farthest,
            JsonSerializer.Serialize(map.Levels.Select((level, n) => LevelView.From(level, n, side, assets)), JsonSerializerOptions.Web),
            [.. map.Places.Select(p => Marker.From(p, world.Find(p.Slug)!, side, buildings, assets, path))
                .Concat(buildings.All.Where(b => b.Landmark).Select(b => Marker.From(b, side, buildings, world.Projection, assets, path)))
                .OrderBy(m => m.Y)],      // far to near
            [.. buildings.All.Where(b => !b.Landmark).OrderBy(b => world.Projection.ToGround(b.Lat, b.Lon).From(side).ToWorld().Y).Select(b => BuildingMarker.From(b, side, buildings, world.Projection, assets, Link.To(b).Href == path))],
            map.Suburbs, slots is not null, [.. otherSlots.Select(s => SlotMarker.From(s, side, world.Projection))], panelView, panel);
    }

    /// <summary>"x y width" in map units.</summary>
    private static string StartAt(WorldMap world, Side side, StartView start)
    {
        var (x, y) = world.Projection.ToGround(start.Lat, start.Lon).From(side).ToWorld();
        return string.Create(CultureInfo.InvariantCulture, $"{x:F1} {y:F1} {Units(StartView.ToMapWidth(start.Width))}");
    }

    private static string Units(double value) => value.ToString("F1", CultureInfo.InvariantCulture);
}
