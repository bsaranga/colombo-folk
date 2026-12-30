using System.Text.Json;
using ColomboFolk.World;

namespace ColomboFolk.Buildings;

/// <summary>Picture of a building, in metres. FrontX/FrontY is where its nearest ground
/// corner sits inside the picture. Turn is degrees anticlockwise from facing due west. Widths are the pixel
/// widths it is available in, smallest first. Written by scripts/prepare-sprites.py.</summary>
public sealed record Sprite(double Frontage, double Depth, double Turn, double Width, double Height, double FrontX, double FrontY, int[] Widths);

/// <summary>A building shown as a picture. Lat/Lon is the middle of its plot. Its
/// direction is fixed by the picture: see Sprite.Turn.</summary>
public sealed record Building(string Slug, string Name, string About, double Lat, double Lon, string Sprite);

public sealed class BuildingCatalog
{
    public required IReadOnlyList<Building> All { get; init; }
    public required IReadOnlyDictionary<string, Sprite> Sprites { get; init; }

    public Building? Find(string slug) => All.FirstOrDefault(b => b.Slug == slug);

    public static BuildingCatalog Load(string folder)
    {
        var catalog = new BuildingCatalog
        {
            All = Read<List<Building>>(Path.Combine(folder, "buildings.json")),
            Sprites = Read<Dictionary<string, Sprite>>(Path.Combine(folder, "sprites.json")),
        };
        if (catalog.All.FirstOrDefault(b => !catalog.Sprites.ContainsKey(b.Sprite)) is { } bad)
            throw new InvalidDataException($"{bad.Slug} uses unknown sprite '{bad.Sprite}'. Run scripts/prepare-sprites.py.");
        return catalog;
    }

    private static T Read<T>(string path) =>
        JsonSerializer.Deserialize<T>(File.ReadAllText(path), JsonSerializerOptions.Web)
        ?? throw new InvalidDataException($"{path} is empty.");
}
