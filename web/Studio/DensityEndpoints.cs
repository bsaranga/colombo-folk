using ColomboFolk.Buildings;
using ColomboFolk.Rendering;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

/// <summary>The part of the studio that says where the first buildings go: hotspots, drawn as heat on the map of the land.</summary>
public static class DensityEndpoints
{
    internal const string Root = "/studio/density";

    public static void MapDensity(this IEndpointRouteBuilder studio)
    {
        var density = studio.MapGroup("/density");

        density.MapGet("", (HttpContext http, HotspotStore store, LandOffice office, WorldMap world) =>
            Show(http, "Density", "studio/density/hotspots", HotspotList.From(store, office, world)));

        density.MapGet("/new", (HttpContext http, HotspotStore store, WorldMap world, BuildingCatalog buildings, string? from) =>
        {
            var form = world.Find(from ?? "") is { } place ? HotspotForm.Around(place.Name, place.Lat, place.Lon)
                : buildings.Find(from ?? "") is { } building ? HotspotForm.Around(building.Name, building.Lat, building.Lon) : HotspotForm.Empty;
            return Show(http, "New hotspot", "studio/density/hotspot", HotspotPanel.New(form, store, world, buildings));
        });

        density.MapPost("", async (HttpContext http, HotspotStore store, WorldMap world, BuildingCatalog buildings) =>
        {
            var form = HotspotForm.From(await http.Request.ReadFormAsync());
            var (hotspot, problems) = form.Check(null, world);
            if (hotspot is not null && (hotspot.Slug == "new" || store.Find(hotspot.Slug) is not null)) problems = ["There is already a hotspot with that name."];
            if (problems.Count > 0) return Show(http, "New hotspot", "studio/density/hotspot", HotspotPanel.New(form, store, world, buildings, problems), 422);
            store.Save(hotspot!);
            return StudioEndpoints.SeeOther(http, $"{Root}/{hotspot!.Slug}");
        });

        density.MapGet("/{slug}", (HttpContext http, string slug, HotspotStore store) =>
            store.Find(slug) is { } hotspot ? Show(http, hotspot.Name, "studio/density/hotspot", HotspotPanel.Of(hotspot, HotspotForm.From(hotspot))) : WorldEndpoints.NotFound());

        density.MapPost("/{slug}", async (HttpContext http, string slug, HotspotStore store, WorldMap world) =>
        {
            if (store.Find(slug) is not { } old) return WorldEndpoints.NotFound();
            var form = HotspotForm.From(await http.Request.ReadFormAsync());
            var (hotspot, problems) = form.Check(slug, world);
            if (hotspot is null) return Show(http, old.Name, "studio/density/hotspot", HotspotPanel.Of(old, form, problems), 422);
            store.Save(hotspot);
            return StudioEndpoints.SeeOther(http, $"{Root}/{slug}");
        });

        density.MapPost("/{slug}/delete", (HttpContext http, string slug, HotspotStore store) =>
        {
            if (store.Find(slug) is null) return WorldEndpoints.NotFound();
            store.Delete(slug);
            return StudioEndpoints.SeeOther(http, Root);
        });
    }

    private static Page Show(HttpContext http, string title, string view, object panel, int statusCode = 200) =>
        StudioEndpoints.Show(http, StudioSection.Density, title, view, panel, statusCode);
}
