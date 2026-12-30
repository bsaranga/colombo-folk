using ColomboFolk.Buildings;
using ColomboFolk.Rendering;
using ColomboFolk.Studio;
using Microsoft.Extensions.Options;

namespace ColomboFolk.World;

/// <summary>
/// Every URL here is a page: the map with something in its panel. htmx asks for the
/// same URLs and gets only the panel, because the map on screen is still good.
/// </summary>
public static class WorldEndpoints
{
    public static void MapWorld(this IEndpointRouteBuilder routes)
    {
        routes.MapGet("/", (HttpContext http) => Show(http, "Colombo Folk", "partials/nothing"));

        routes.MapGet("/places", (HttpContext http, WorldMap world, BuildingCatalog buildings) =>
            Show(http, "Places", "partials/places", PlaceList.From(world, buildings)));

        routes.MapGet("/places/{slug}", (HttpContext http, WorldMap world, string slug) =>
            world.Find(slug) is { } place ? Show(http, place.Name, "partials/place", PlaceCard.From(place, world)) : NotFound());

        routes.MapGet("/buildings/{slug}", (HttpContext http, WorldMap world, BuildingCatalog buildings, string slug) =>
            buildings.Find(slug) is { } building ? Show(http, building.Name, "partials/place", PlaceCard.From(building, world)) : NotFound());
    }

    internal static Page NotFound() => Page.View("errors/404", title: "Not found", statusCode: 404);

    /// <summary>The map with something in its panel, or only the panel if htmx asks for that.</summary>
    internal static Page Show(HttpContext http, string title, string panelView, object? panel = null, int statusCode = 200)
    {
        http.Response.Headers.Vary = "HX-Request-Type, Cookie";
        if (http.Request.Headers["HX-Request-Type"] == "partial")
            return Page.Fragment("panel", new PanelView(panelView, panel), title);

        var services = http.RequestServices;
        var map = MapView.From(
            Sides.Preferred(http), services.GetRequiredService<WorldMap>(), services.GetRequiredService<BuildingCatalog>(),
            services.GetRequiredService<IOptionsMonitor<StartView>>().CurrentValue,
            services.GetRequiredService<IOptionsMonitor<ZoomLimits>>().CurrentValue, services.GetRequiredService<Assets>(),
            services.GetService<SlotStore>(), panelView, panel, http.Request.Path.Value ?? "/");
        return Page.View("map", map, title, statusCode);
    }
}
