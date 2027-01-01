using System.Text.Json;

namespace ColomboFolk.World;

/// <summary>A real location in the game world. East/North are metres from the map origin, and
/// Radius is how far its footprint reaches.</summary>
public sealed record Place(string Slug, string Name, string About, double Lat, double Lon, double East, double North, double Radius)
{
    public Ground Ground => new(East, North);
}

/// <summary>One level of detail, cut into square tiles. Size is in metres, Until is the
/// closest zoom it is for in metres per pixel, Tiles are "column-row".</summary>
public sealed record TileLevel(double Size, double Until, IReadOnlyList<string> Tiles);

/// <summary>A part of a district, from data/suburbs.json. District is the slug of one in data/districts.json,
/// East/North where its name goes.</summary>
public sealed record Suburb(string Name, string District, string KnownFor, double East, double North);

/// <summary>The world as drawn by scripts/generate-map.py. Bounds are the left, top, width and height of the
/// studio's map, in metres with Y pointing south. Read-only for now; player state will live beside it, not in it.</summary>
public sealed record WorldMap(
    double OriginE, double OriginN, double[] Bounds, IReadOnlyList<TileLevel> Levels, IReadOnlyList<Place> Places, IReadOnlyList<Suburb> Suburbs)
{
    public Projection Projection => new(OriginE, OriginN);

    /// <summary>Whether a position is on the studio's map.</summary>
    public bool Contains(double lat, double lon)
    {
        if (lat is < 6 or > 8 || lon is < 79 or > 81) return false;     // the projection is only right near Colombo
        var (x, y) = (Projection.ToGround(lat, lon).East, -Projection.ToGround(lat, lon).North);
        return x >= Bounds[0] && x <= Bounds[0] + Bounds[2] && y >= Bounds[1] && y <= Bounds[1] + Bounds[3];
    }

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
