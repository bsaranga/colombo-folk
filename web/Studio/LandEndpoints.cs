using ColomboFolk.Rendering;
using ColomboFolk.World;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Studio;

/// <summary>The part of the studio that lays out the land: districts, the plots between the
/// streets, and the parcels in them. Its map is seen from straight above, north up.</summary>
public static class LandEndpoints
{
    internal const string Root = "/studio/land";

    public static void MapLand(this IEndpointRouteBuilder studio)
    {
        var land = studio.MapGroup("/land");

        land.MapGet("", (HttpContext http, LandOffice office) => Show(http, "Land", "studio/land/districts", DistrictList.From(office)));

        land.MapGet("/new", (HttpContext http, LandOffice office, string? from) =>
        {
            var start = office.Land?.Suggested.FirstOrDefault(s => s.Name == from);
            return Show(http, "New district", "studio/land/district", DistrictPanel.New(start is null ? DistrictForm.Empty : DistrictForm.From(start), office));
        });

        land.MapPost("", async (HttpContext http, LandOffice office, WorldMap world) =>
        {
            var form = DistrictForm.From(await http.Request.ReadFormAsync());
            var (district, problems) = form.Check(null, http.Request.Form["then"].ToString(), world);
            if (district is not null && (district.Slug is "new" or "plots" || office.Plan.Find(district.Slug) is not null))
                problems = ["There is already a district with that name."];
            if (problems.Count == 0 && await office.ChangeAsync(plan => plan.With(district!), http.RequestAborted) is { } error) problems = [error];
            return problems.Count > 0 ? Show(http, "New district", "studio/land/district", DistrictPanel.New(form, office, problems), 422)
                : SeeOther(http, $"{Root}/{district!.Slug}");
        });

        land.MapGet("/{slug}", (HttpContext http, string slug, LandOffice office, WorldMap world) =>
            office.Plan.Find(slug) is { } district ? Show(http, district.Name, "studio/land/district", DistrictPanel.Of(district, DistrictForm.From(district), office, world)) : WorldEndpoints.NotFound());

        land.MapPost("/{slug}", async (HttpContext http, string slug, LandOffice office, WorldMap world) =>
        {
            if (office.Plan.Find(slug) is not { } old) return WorldEndpoints.NotFound();
            var form = DistrictForm.From(await http.Request.ReadFormAsync());
            var (district, problems) = form.Check(old, http.Request.Form["then"].ToString(), world);
            if (problems.Count == 0 && await office.ChangeAsync(plan => plan.With(district!), http.RequestAborted) is { } error) problems = [error];
            return problems.Count > 0 ? Show(http, old.Name, "studio/land/district", DistrictPanel.Of(old, form, office, world, problems), 422)
                : SeeOther(http, $"{Root}/{slug}");
        });

        land.MapPost("/{slug}/delete", async (HttpContext http, string slug, LandOffice office, WorldMap world) =>
        {
            if (office.Plan.Find(slug) is not { } old) return WorldEndpoints.NotFound();
            return await office.ChangeAsync(plan => plan.Without(slug), http.RequestAborted) is { } error
                ? Show(http, old.Name, "studio/land/district", DistrictPanel.Of(old, DistrictForm.From(old), office, world, [error]), 422)
                : SeeOther(http, Root);
        });

        // All plots and parcels, for the map to draw. The address changes with the land.
        land.MapGet("/plots", (HttpContext http, LandOffice office, string? v) =>
        {
            if (office.Land is not { } all) return Results.NotFound();
            http.Response.Headers.CacheControl = v == all.Version ? "private, max-age=31536000, immutable" : "no-cache";
            return Results.Bytes(all.ToDrawing(office.Plan), "application/json");
        });

        land.MapGet("/plots/{id}", (HttpContext http, string id, LandOffice office) =>
            office.Land?.Find(id) is { } plot ? Show(http, $"Plot {id}", "studio/land/plot", PlotPanel.Of(plot, office)) : WorldEndpoints.NotFound());

        land.MapPost("/plots/{id}", async (HttpContext http, string id, LandOffice office) =>
        {
            if (office.Land?.Find(id) is not { } plot) return WorldEndpoints.NotFound();
            var form = await http.Request.ReadFormAsync();
            var (choice, front, depth) = (form["parcels"].ToString(), form["front"].ToString(), form["depth"].ToString());
            var seed = (office.Plan.Plots.GetValueOrDefault(id)?.Seed ?? 0) + 1;
            var size = ParcelSize.Parse(front, depth, seed);
            var problem = choice is not ("district" or "own" or "open") ? "Choose what to do with this plot."
                : choice == "own" && size is null ? "Parcels are 4 to 100 metres wide and 6 to 150 metres deep."
                : await office.ChangeAsync(plan => choice == "district" ? plan.WithoutPlot(id) : plan.With(id, choice == "own" ? size : null), http.RequestAborted);
            return problem is null ? SeeOther(http, $"{Root}/plots/{id}")
                : Show(http, $"Plot {id}", "studio/land/plot", PlotPanel.Of(plot, office, problem, choice, front, depth), 422);
        });
    }

    private static IResult SeeOther(HttpContext http, string path)
    {
        http.Response.Headers.Location = path;
        return Results.StatusCode(StatusCodes.Status303SeeOther);
    }

    /// <summary>The map of the land with something in its panel, or only the panel if htmx asks for that.</summary>
    private static Page Show(HttpContext http, string title, string view, object panel, int statusCode = 200)
    {
        http.Response.Headers.Vary = "HX-Request-Type";
        if (http.Request.Headers["HX-Request-Type"] == "partial")
            return Page.Fragment("panel", new PanelView(view, panel), title);

        var services = http.RequestServices;
        var map = LandMapView.From(
            services.GetRequiredService<LandOffice>(), services.GetRequiredService<WorldMap>(), services.GetRequiredService<IOptionsMonitor<StartView>>().CurrentValue,
            services.GetRequiredService<IOptionsMonitor<ZoomLimits>>().CurrentValue, services.GetRequiredService<Assets>(), view, panel);
        return Page.View("studio/land/map", map, title, statusCode);
    }
}
