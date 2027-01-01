using System.Net;

namespace ColomboFolk.Studio;

/// <summary>
/// The studio: where the game is made. It lays out the land (LandEndpoints). It writes to the
/// project's own files, so it only exists in development and only answers this computer.
/// </summary>
public static class StudioEndpoints
{
    public static void AddStudio(this IServiceCollection services)
    {
        services.AddOptions<StudioOptions>().BindConfiguration("Studio", binder => binder.ErrorOnUnknownConfiguration = true);
        services.AddSingleton<Scripts>();
        services.AddSingleton<LandOffice>();
    }

    public static void MapStudio(this IEndpointRouteBuilder routes)
    {
        var studio = routes.MapGroup("/studio").AddEndpointFilter(OnlyFromHere);
        studio.MapGet("", () => Results.Redirect(LandEndpoints.Root));
        studio.MapLand();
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
