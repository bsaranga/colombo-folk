using System.Globalization;
using System.Text.Json;
using ColomboFolk.Buildings;
using ColomboFolk.Rendering;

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
    public static Marker From(Place p, BuildingCatalog catalog, Assets assets, string path) => new(
        p.Name, Link.To(p).Href, Link.To(p).Href == path,
        string.Create(CultureInfo.InvariantCulture, $"--x:{p.X}px;--y:{p.Y}px;--grow:{p.Grow};--drop:{p.Drop}"),
        Math.Round(p.Radius * Math.Sqrt(2) * Ground.Across, 1), Math.Round(p.Radius * Math.Sqrt(2) * Ground.Up, 1),
        [.. p.Pictures.Select(i => PictureView.From(i.Sprite, catalog.Sprites[i.Sprite], i.X, i.Y, assets))], p.Block, p.X, p.Y);
}

/// <summary>What the map-ground component needs to load tiles: the address of each by "column-row".</summary>
public sealed record LevelView(double Size, double Until, IReadOnlyDictionary<string, string> Tiles)
{
    public static LevelView From(TileLevel level, int number, Assets assets) => new(
        level.Size, level.Until, level.Tiles.ToDictionary(t => t, t => assets.Url($"/map/{number}/{t}.svg")));
}

public sealed record MapView(
    string Bounds, double OriginE, double OriginN, string Start, string Closest, double Farthest, string Levels,
    IReadOnlyList<Marker> Markers, IReadOnlyList<BuildingMarker> Buildings, IReadOnlyList<Suburb> Suburbs, string PanelTemplate, object? Panel)
{
    public static MapView From(
        WorldMap world, BuildingCatalog buildings, StartView start, ZoomLimits zoom, Assets assets, string panelView, object? panel, string path) => new(
        string.Join(' ', world.Bounds.Select(b => b.ToString(CultureInfo.InvariantCulture))),
        world.OriginE, world.OriginN,
        StartAt(world, start), Units(StartView.ToMapWidth(zoom.Closest)), zoom.Farthest,
        JsonSerializer.Serialize(world.Levels.Select((level, n) => LevelView.From(level, n, assets)), JsonSerializerOptions.Web),
        [.. world.Places.Select(p => Marker.From(p, buildings, assets, path))],
        [.. buildings.All.Select(b => BuildingMarker.From(b, buildings, world.Projection, assets, Link.To(b).Href == path))],
        world.Suburbs, panelView, panel);

    /// <summary>"x y width" in map units.</summary>
    private static string StartAt(WorldMap world, StartView start)
    {
        var (x, y) = world.Projection.ToGround(start.Lat, start.Lon).ToWorld();
        return string.Create(CultureInfo.InvariantCulture, $"{x:F1} {y:F1} {Units(StartView.ToMapWidth(start.Width))}");
    }

    private static string Units(double value) => value.ToString("F1", CultureInfo.InvariantCulture);
}
