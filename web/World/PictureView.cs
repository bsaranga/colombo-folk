using ColomboFolk.Buildings;
using ColomboFolk.Rendering;

namespace ColomboFolk.World;

/// <summary>A painted picture on the map. Sources lists its copies, smallest first, as
/// "width address, width address": the map-world component loads the one the zoom calls for, once the
/// picture is on screen.</summary>
public sealed record PictureView(double X, double Y, double Width, double Height, string Sources)
{
    public static PictureView From(string name, Sprite sprite, double x, double y, Assets assets) => new(
        x, y, sprite.Width, sprite.Height,
        string.Join(", ", sprite.Widths.Select((width, i) =>
            $"{width} {assets.Url(i == sprite.Widths.Length - 1 ? $"/sprites/{name}.webp" : $"/sprites/{name}-{width}.webp")}")));
}
