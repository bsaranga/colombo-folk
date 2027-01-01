using System.Text.Json;

namespace ColomboFolk.Buildings;

/// <summary>A building that players can open, besides the places. Lat/Lon is the middle of its plot.</summary>
public sealed record Building(string Slug, string Name, string About, double Lat, double Lon);

/// <summary>The buildings in Data/buildings.json. That file also has what scripts/generate-city.py needs to build them.</summary>
public sealed record BuildingCatalog(IReadOnlyList<Building> All)
{
    public Building? Find(string slug) => All.FirstOrDefault(b => b.Slug == slug);

    public static BuildingCatalog Load(string path) =>
        new(JsonSerializer.Deserialize<List<Building>>(File.ReadAllText(path), JsonSerializerOptions.Web)
            ?? throw new InvalidDataException($"{path} is empty."));
}
