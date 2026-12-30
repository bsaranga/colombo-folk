using System.Text.Json;
using ColomboFolk.World;

namespace ColomboFolk.Buildings;

/// <summary>Picture of a building from one side of the map, in metres. FrontX/FrontY is where its nearest ground
/// corner sits inside the picture. Turn is degrees anticlockwise from facing due west. Widths are the pixel
/// widths it is available in, smallest first. Written by scripts/prepare-sprites.py.</summary>
public sealed record Sprite(double Frontage, double Depth, double Turn, double Width, double Height, double FrontX, double FrontY, int[] Widths);

/// <summary>A building shown as a picture. Lat/Lon is the middle of its plot. Its
/// direction is fixed by the picture: see Sprite.Turn. Those made in the studio also have a
/// Plot, their outline as [east, north] in metres from the middle, and can be landmarks,
/// which carry their name on the map.</summary>
public sealed record Building(
    string Slug, string Name, string About, double Lat, double Lon, string Sprite, bool Landmark = false, double Height = 0, double[][]? Plot = null);

public sealed class BuildingCatalog
{
    public required IReadOnlyList<Building> All { get; init; }
    /// <summary>The pictures painted for each side of the map, by name.</summary>
    public required IReadOnlyDictionary<string, IReadOnlyDictionary<string, Sprite>> Sprites { get; init; }

    /// <summary>The building's picture for this side, or null if none has been painted.</summary>
    public Sprite? Picture(Building building, Side side) => Sprites[side.Name()].GetValueOrDefault(building.Sprite);

    /// <summary>Any picture of the building, for the size of its plot, which is the same from every side.</summary>
    public Sprite Plot(Building building) => Sprites.Values.Select(s => s.GetValueOrDefault(building.Sprite)).First(s => s is not null)!;

    public Building? Find(string slug) => All.FirstOrDefault(b => b.Slug == slug);

    public static BuildingCatalog Load(string folder)
    {
        var catalog = new BuildingCatalog
        {
            All = Read<List<Building>>(Path.Combine(folder, "buildings.json")),
            Sprites = Read<Dictionary<string, IReadOnlyDictionary<string, Sprite>>>(Path.Combine(folder, "sprites.json")),
        };
        if (catalog.All.FirstOrDefault(b => !catalog.Sprites.Values.Any(s => s.ContainsKey(b.Sprite))) is { } bad)
            throw new InvalidDataException($"{bad.Slug} uses unknown sprite '{bad.Sprite}'. Run scripts/prepare-sprites.py.");
        if (catalog.All.FirstOrDefault(b => b.Landmark && b.Plot is null) is { } plain)
            throw new InvalidDataException($"{plain.Slug} is a landmark, so it needs a plot.");
        return catalog;
    }

    private static T Read<T>(string path) =>
        JsonSerializer.Deserialize<T>(File.ReadAllText(path), JsonSerializerOptions.Web)
        ?? throw new InvalidDataException($"{path} is empty.");
}
