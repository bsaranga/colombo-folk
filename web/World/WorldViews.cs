using System.Globalization;
using ColomboFolk.Buildings;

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
