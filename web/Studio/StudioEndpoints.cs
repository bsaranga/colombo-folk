using System.Net;
using ColomboFolk.Buildings;
using ColomboFolk.Rendering;
using ColomboFolk.World;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Studio;

/// <summary>
/// The studio: mark a slot on the map, describe what goes there, and have it painted. It
/// writes to the project's own files, so it only exists in development and only answers
/// this computer. Its pages are a flat map to draw on, with a form in the panel.
/// </summary>
public static class StudioEndpoints
{
    public static void AddStudio(this IServiceCollection services)
    {
        services.AddOptions<StudioOptions>().BindConfiguration("Studio", binder => binder.ErrorOnUnknownConfiguration = true);
        services.AddSingleton<SlotStore>();
        services.AddSingleton<Painter>();
        services.AddHostedService(provider => provider.GetRequiredService<Painter>());
    }

    public static void MapStudio(this IEndpointRouteBuilder routes)
    {
        var studio = routes.MapGroup("/studio").AddEndpointFilter(OnlyFromHere);

        studio.MapGet("", (HttpContext http, SlotStore slots, Painter painter) =>
            Show(http, "Studio", "studio/slots", SlotList.From(slots.All(), painter)));

        studio.MapGet("/new", (HttpContext http) => Show(http, "New slot", "studio/slot", SlotPanel.New(SlotForm.Empty)));

        studio.MapPost("", async (HttpContext http, SlotStore slots, Painter painter, WorldMap world, BuildingCatalog buildings) =>
        {
            var form = SlotForm.From(await http.Request.ReadFormAsync());
            var (slot, problems) = form.Check(null, world, promptNeeded: !ForAgent(http));
            if (slot is not null && IsTaken(slot.Slug, slots, world, buildings)) problems = ["There is already something with that name. Choose another."];
            return problems.Count > 0 ? Show(http, "New slot", "studio/slot", SlotPanel.New(form, problems), 422) : Keep(http, slot!, slots, painter);
        });

        studio.MapGet("/{slug}", (HttpContext http, string slug, SlotStore slots, Painter painter, BuildingCatalog buildings) =>
            slots.Find(slug) is { } slot ? Show(http, slot.Name, "studio/slot", SlotPanel.Of(slot, SlotForm.From(slot), slots, painter, buildings)) : NotFound());

        studio.MapPost("/{slug}", async (HttpContext http, string slug, SlotStore slots, Painter painter, WorldMap world, BuildingCatalog buildings) =>
        {
            if (slots.Find(slug) is not { } old) return NotFound();
            if (painter.Of(slug) is { Busy: true }) return SeeOther(http, $"/studio/{slug}");
            var form = SlotForm.From(await http.Request.ReadFormAsync());
            var (slot, problems) = form.Check(slug, world, promptNeeded: !ForAgent(http));
            return slot is null ? Show(http, old.Name, "studio/slot", SlotPanel.Of(old, form, slots, painter, buildings, problems), 422) : Keep(http, slot, slots, painter);
        });

        studio.MapPost("/{slug}/delete", async (HttpContext http, string slug, SlotStore slots, Painter painter, BuildingCatalog buildings) =>
        {
            if (slots.Find(slug) is not { } slot) return NotFound();
            if (painter.Of(slug) is { Busy: true }) return SeeOther(http, $"/studio/{slug}");
            if (buildings.Find(slug) is not null || slots.Template(slug, "starboard") is not null || slots.Template(slug, "larboard") is not null)
                if (await painter.RemoveAsync(slug, http.RequestAborted) is { } error)
                    return Show(http, slot.Name, "studio/slot", SlotPanel.Of(slot, SlotForm.From(slot), slots, painter, buildings, [error]), 422);
            slots.Delete(slug);
            return SeeOther(http, "/studio");
        });

        studio.MapGet("/{slug}/progress", (string slug, SlotStore slots, Painter painter) =>
            slots.Find(slug) is null ? NotFound() : Page.Fragment("studio/progress", ProgressView.Of(slug, painter, asked: true), "Studio"));

        studio.MapGet("/{slug}/template/{side}", (HttpContext http, string slug, string side, SlotStore slots) =>
        {
            http.Response.Headers.CacheControl = "no-cache";
            return Sides.Parse(side) is { } known && slots.Template(slug, known.Name()) is { } path ? Results.File(path, "image/png") : Results.NotFound();
        });
    }

    private static IResult Keep(HttpContext http, Slot slot, SlotStore slots, Painter painter)
    {
        slots.Save(slot);
        if (ForAgent(http)) painter.Enqueue(slot.Slug, PaintedBy.Agent);
        else if (http.Request.Form["then"] == "generate") painter.Enqueue(slot.Slug, PaintedBy.ThisComputer);
        return SeeOther(http, $"/studio/{slot.Slug}");
    }

    private static bool ForAgent(HttpContext http) => http.Request.Form["then"] == "agent";

    private static bool IsTaken(string slug, SlotStore slots, WorldMap world, BuildingCatalog buildings) =>
        slug is "new" or "work" || slots.Find(slug) is not null || world.Find(slug) is not null || buildings.Find(slug) is not null
        || buildings.Sprites.Values.Any(sprites => sprites.ContainsKey(slug));

    private static IResult SeeOther(HttpContext http, string path)
    {
        http.Response.Headers.Location = path;
        return Results.StatusCode(StatusCodes.Status303SeeOther);
    }

    private static Page NotFound() => WorldEndpoints.NotFound();

    /// <summary>The flat map with something in its panel, or only the panel if htmx asks for that.</summary>
    private static Page Show(HttpContext http, string title, string view, object panel, int statusCode = 200)
    {
        http.Response.Headers.Vary = "HX-Request-Type, Cookie";
        if (http.Request.Headers["HX-Request-Type"] == "partial")
            return Page.Fragment("panel", new PanelView(view, panel), title);

        var services = http.RequestServices;
        var map = MapView.From(
            Sides.Preferred(http), services.GetRequiredService<WorldMap>(), services.GetRequiredService<BuildingCatalog>(),
            services.GetRequiredService<IOptionsMonitor<StartView>>().CurrentValue,
            services.GetRequiredService<IOptionsMonitor<ZoomLimits>>().CurrentValue, services.GetRequiredService<Assets>(),
            services.GetRequiredService<SlotStore>(), view, panel, http.Request.Path.Value ?? "/studio");
        return Page.View("studio/map", map, title, statusCode);
    }

    /// <summary>Refuses other computers, and other websites open in this computer's browser.</summary>
    private static async ValueTask<object?> OnlyFromHere(EndpointFilterInvocationContext context, EndpointFilterDelegate next)
    {
        var http = context.HttpContext;
        var here = http.Connection.RemoteIpAddress is not { } address || IPAddress.IsLoopback(address);
        var named = http.Request.Host.Host is "localhost" or "127.0.0.1" or "[::1]";
        var changes = !HttpMethods.IsGet(http.Request.Method);
        var elsewhere = http.Request.Headers["Sec-Fetch-Site"].ToString() is not ("" or "same-origin" or "none")
            || http.Request.Headers.Origin.ToString() is { Length: > 0 } origin && origin != $"{http.Request.Scheme}://{http.Request.Host}";
        return here && named && !(changes && elsewhere) ? await next(context) : Results.StatusCode(StatusCodes.Status403Forbidden);
    }
}
