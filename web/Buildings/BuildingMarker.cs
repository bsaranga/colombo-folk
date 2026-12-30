using System.Globalization;
using ColomboFolk.Rendering;
using ColomboFolk.World;

namespace ColomboFolk.Buildings;

/// <summary>One building on the map, always at true scale. Without a picture for this side of
/// the map, only its plot is shown.</summary>
public sealed record BuildingMarker(
    string Name, string Href, bool Selected, string Style, string Plot,
    PictureView? Picture)
{
    public static BuildingMarker From(Building b, Side side, BuildingCatalog catalog, Projection projection, Assets assets, bool selected)
    {
        var (sprite, plot) = (catalog.Picture(b, side), catalog.Plot(b));
        var (x, y) = projection.ToGround(b.Lat, b.Lon).From(side).ToWorld();
        var (halfDepth, halfFront) = (plot.Depth / 2, plot.Frontage / 2);
        // Plot corners around the centre, which half a turn leaves where they are. The one
        // nearest to the viewer anchors the picture.
        var (sin, cos) = Math.SinCos(double.DegreesToRadians(plot.Turn));
        Ground Corner(double along, double across) => new(along * cos - across * sin, along * sin + across * cos);
        Ground[] corners = [Corner(-halfDepth, -halfFront), Corner(halfDepth, -halfFront), Corner(halfDepth, halfFront), Corner(-halfDepth, halfFront)];
        var front = corners[0].ToWorld();
        var outline = b.Plot is null ? corners.AsEnumerable() : b.Plot.Select(c => new Ground(c[0], c[1]).From(side));
        return new(
            b.Name, $"/buildings/{b.Slug}", selected,
            string.Create(CultureInfo.InvariantCulture, $"--x:{x:F2}px;--y:{y:F2}px"),
            string.Join(' ', outline.Select(c => c.ToWorld()).Select(p => string.Create(CultureInfo.InvariantCulture, $"{p.X:F2},{p.Y:F2}"))),
            sprite is null ? null : PictureView.From(side, b.Sprite, sprite, Math.Round(front.X - sprite.FrontX, 3), Math.Round(front.Y - sprite.FrontY, 3), assets));
    }
}
