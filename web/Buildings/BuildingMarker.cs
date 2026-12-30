using System.Globalization;
using ColomboCommons.World;

namespace ColomboCommons.Buildings;

/// <summary>One building on the map, always at true scale. Span is how many metres of
/// map to show around it when it is opened.</summary>
public sealed record BuildingMarker(
    string Name, string Href, bool Selected, string Style, string Plot,
    string Image, double ImageX, double ImageY, double Width, double Height, double Span)
{
    public static BuildingMarker From(Building b, BuildingCatalog catalog, Projection projection, bool selected)
    {
        var sprite = catalog.Sprites[b.Sprite];
        var (x, y) = projection.ToGround(b.Lat, b.Lon).ToWorld();
        var (halfDepth, halfFront) = (sprite.Depth / 2, sprite.Frontage / 2);
        // Plot corners around the centre; the nearest one, south-west, anchors the picture.
        var (sin, cos) = Math.SinCos(double.DegreesToRadians(sprite.Turn));
        Ground Corner(double along, double across) => new(along * cos - across * sin, along * sin + across * cos);
        Ground[] corners = [Corner(-halfDepth, -halfFront), Corner(halfDepth, -halfFront), Corner(halfDepth, halfFront), Corner(-halfDepth, halfFront)];
        var front = corners[0].ToWorld();
        return new(
            b.Name, $"/buildings/{b.Slug}", selected,
            string.Create(CultureInfo.InvariantCulture, $"--x:{x:F2}px;--y:{y:F2}px"),
            string.Join(' ', corners.Select(c => c.ToWorld()).Select(p => string.Create(CultureInfo.InvariantCulture, $"{p.X:F2},{p.Y:F2}"))),
            $"/sprites/{b.Sprite}.webp",
            Math.Round(front.X - sprite.FrontX, 3), Math.Round(front.Y - sprite.FrontY, 3), sprite.Width, sprite.Height,
            Math.Max(60, Math.Round(2 * Math.Max(sprite.Depth, sprite.Frontage))));
    }
}
