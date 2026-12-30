using System.Text.Json;

namespace ColomboFolk.World;

/// <summary>A real location in the game world. East/North are metres from the map
/// origin; X/Y are the same point in map units. Block is a plain drawing of it, for when it
/// has no pictures.</summary>
public sealed record Place(
    string Slug, string Name, string About,
    double Lat, double Lon, double East, double North, double X, double Y,
    double Grow, double Drop, double Radius, IReadOnlyList<PlacedPicture> Pictures, string Block)
{
    public Ground Ground => new(East, North);
}

/// <summary>A picture from sprites.json. X/Y is its top left corner, from the place.</summary>
public sealed record PlacedPicture(string Sprite, double X, double Y);

/// <summary>One level of detail, cut into square tiles. Size is in map units, Until is the
/// closest zoom it is for in metres per pixel, Tiles are "column-row".</summary>
public sealed record TileLevel(double Size, double Until, IReadOnlyList<string> Tiles);

public sealed record Suburb(string Name, double X, double Y);

/// <summary>The world as drawn by scripts/generate-map.py. Read-only for now; player
/// state will live beside it, not in it.</summary>
public sealed record WorldMap(
    double OriginE, double OriginN, double[] Bounds, IReadOnlyList<TileLevel> Levels,
    IReadOnlyList<Place> Places, IReadOnlyList<Suburb> Suburbs)
{
    public Projection Projection => new(OriginE, OriginN);

    public Place? Find(string slug) => Places.FirstOrDefault(p => p.Slug == slug);

    /// <summary>The closest landmarks to a point, leaving out any standing exactly on it.</summary>
    public IEnumerable<(Place Place, double Metres)> Nearest(Ground from, int count) => Places
        .Select(p => (Place: p, Metres: double.Hypot(p.East - from.East, p.North - from.North)))
        .Where(p => p.Metres > 0).OrderBy(p => p.Metres).Take(count);

    public static WorldMap Load(string path)
    {
        using var file = File.OpenRead(path);
        return JsonSerializer.Deserialize<WorldMap>(file, JsonSerializerOptions.Web)
            ?? throw new InvalidDataException($"{path} is empty. Run scripts/generate-map.py.");
    }
}
