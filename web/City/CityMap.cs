using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;
using ColomboFolk.Buildings;
using ColomboFolk.Rendering;
using ColomboFolk.World;

namespace ColomboFolk.City;

/// <summary>Pictures is the name of a set of pictures; Kind is plain, cutout or stain.</summary>
public sealed record CityMaterial(string Pictures, string Kind);

/// <summary>A building modelled by hand, in two levels of detail. Faces is the compass direction of its
/// front, Top its height, Radius how far it reaches and Up how high its ground is, in metres. Href is the place it belongs to.</summary>
public sealed record CityLandmark(string Name, string Href, double East, double North, double Faces, double Top, double Radius, double Up = 0);

/// <summary>Where one copy of a model stands. Faces and Up are as for a landmark.</summary>
public sealed record CitySpot(double East, double North, double Up, double Faces);

/// <summary>A building that stands in several places, from data/placed.json. Levels says from how many metres each of its files is shown.</summary>
public sealed record CityModel(string Name, IReadOnlyDictionary<string, double> Levels, IReadOnlyList<CitySpot> At);

/// <summary>Made by 3d-experiments/library/plants/make.py: Kinds are in the order of the numbers in the files of plants.</summary>
public sealed record CityPlants(IReadOnlyList<double> Up, double Frame, [property: JsonPropertyName("plants")] IReadOnlyDictionary<string, JsonElement> Kinds);

/// <summary>How many points the grid of heights has on a side, and how many metres are between them.</summary>
public sealed record CityHeights(double Step, int Count);

/// <summary>The 3D city as made by scripts/generate-city.py. Tiles are squares of buildings; Masses, the same
/// buildings as bare shapes, and Ground are in larger squares, a Block wide. All are "column-row", counted
/// from West and South, which are metres from the map origin. Water, Things (railways and bridges), Trees and Under
/// (undergrowth) are the squares of ground that have some. Layers is how many metres each picture of the ground covers,
/// and Plants what the browser has to know about them. Edge is how far the middle of the
/// view may go: the corners of a shape without dents, anticlockwise.</summary>
public sealed record CityMap(
    double Tile, double Block, double West, double South, IReadOnlyList<double[]> Edge, int Buildings,
    IReadOnlyList<string> Tiles, IReadOnlyList<string> Masses, IReadOnlyList<string> Ground,
    IReadOnlyList<string> Water, IReadOnlyList<string> Things, IReadOnlyList<string> Trees, IReadOnlyList<string> Under,
    CityHeights Heights, IReadOnlyList<double> Layers, CityPlants Plants,
    IReadOnlyList<CityLandmark> Landmarks, IReadOnlyDictionary<string, CityMaterial> Materials, IReadOnlyList<CityModel>? Models = null)
{
    public static CityMap Load(string path) =>
        JsonSerializer.Deserialize<CityMap>(File.ReadAllText(path), JsonSerializerOptions.Web)
            ?? throw new InvalidDataException($"{path} is empty. Run scripts/generate-city.py.");
}

/// <summary>A place a player can open. At is "east north height radius" in metres.</summary>
public sealed record CityPlace(string Name, string Href, string At, bool Selected);

/// <summary>Scene is empty until the city has been made. Chart is the address of the small map, and Bounds what it covers: left, top, width and height.</summary>
public sealed record CityView(string Scene, string Start, string Chart, string Bounds, IReadOnlyList<CityPlace> Places, bool Studio, string PanelTemplate, object? Panel)
{
    public static CityView From(
        CityMap? city, WorldMap world, BuildingCatalog buildings, StartView start, Assets assets, bool studio, string panelView, object? panel, string path)
    {
        var scene = city is null ? null : new
        {
            city.Tile, city.Block, city.West, city.South, city.Edge, city.Buildings,
            Sky = assets.Url("/city/library/sky.hdr"),
            Tiles = Files("tiles", city.Tiles),
            Masses = Files("masses", city.Masses),
            Things = Files("ground", city.Things),
            Land = new
            {
                city.Block, city.West, city.South, city.Heights, city.Layers,
                HeightsFile = assets.Url("/city/heights.bin"),
                Rim = assets.Url("/city/ground/edge.glb"),
                Kinds = assets.Url("/city/library/ground_base.webp"),
                Reliefs = assets.Url("/city/library/ground_relief.avif"),
                Whole = new { Streets = assets.Url("/city/ground/whole-streets.webp"), Water = assets.Url("/city/ground/whole-water.webp"), Cover = assets.Url("/city/ground/whole-cover.webp"), Swell = assets.Url("/city/ground/whole-swell.avif"), Tones = assets.Url("/city/ground/whole-tones.webp") },
                Waves = assets.Url("/city/library/waves.avif"),
                Ground = city.Ground.ToDictionary(n => n, n => new { Streets = assets.Url($"/city/ground/{n}-streets.webp"), Cover = assets.Url($"/city/ground/{n}-cover.webp") }),
                Water = Files("ground", city.Water, "-water.webp"),
            },
            Plants = new
            {
                city.Plants.Up, city.Plants.Frame, city.Plants.Kinds,
                Models = assets.Url("/city/library/plants.glb"),
                Near = assets.Url("/city/library/plants_near.webp"),
                Far = assets.Url("/city/library/plants_far.webp"),
                Normals = assets.Url("/city/library/plants_far_normal.webp"),
                Trees = Files("plants", city.Trees, "-trees.bin"),
                Under = Files("plants", city.Under, "-under.bin"),
            },
            Landmarks = city.Landmarks.Select(l => new
            {
                l.East, l.North, l.Up, l.Faces, l.Radius,
                Near = assets.Url($"/city/landmarks/{l.Name}-near.glb"),
                Far = assets.Url($"/city/landmarks/{l.Name}-far.glb"),
            }),
            Models = (city.Models ?? []).Select(m => new
            {
                m.At,
                Levels = m.Levels.Select(l => new { From = l.Value, File = assets.Url($"/city/models/{m.Name}-{l.Key}.glb") }),
            }),
            Materials = city.Materials.ToDictionary(m => m.Key, m => new
            {
                m.Value.Kind,
                Base = assets.Url($"/city/library/{m.Value.Pictures}_base.webp"),
                Orm = assets.Url($"/city/library/{m.Value.Pictures}_orm.webp"),
                Normal = assets.Url($"/city/library/{m.Value.Pictures}_normal.avif"),
            }),
        };
        var tops = city?.Landmarks.ToDictionary(l => l.Href, l => l.Top) ?? [];
        var at = world.Projection.ToGround(start.Lat, start.Lon);
        return new(
            scene is null ? "" : JsonSerializer.Serialize(scene, JsonSerializerOptions.Web), Numbers(at.East, at.North, start.Width),
            assets.Url("/map/mini.svg"), Numbers(world.Bounds),
            [.. world.Places.Select(p => Place(Link.To(p), p.Ground, p.Radius))
                .Concat(buildings.All.Select(b => Place(Link.To(b), world.Projection.ToGround(b.Lat, b.Lon), 50)))],
            studio, panelView, panel);

        Dictionary<string, string> Files(string folder, IReadOnlyList<string> names, string ending = ".glb") =>
            names.ToDictionary(n => n, n => assets.Url($"/city/{folder}/{n}{ending}"));

        CityPlace Place(Link link, Ground ground, double radius) =>
            new(link.Text, link.Href, Numbers(ground.East, ground.North, tops.GetValueOrDefault(link.Href, 12), radius), link.Href == path);
    }

    private static string Numbers(params double[] values) =>
        string.Join(' ', values.Select(v => v.ToString("F1", CultureInfo.InvariantCulture)));
}
