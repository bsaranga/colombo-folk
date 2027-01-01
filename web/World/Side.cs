namespace ColomboFolk.World;

/// <summary>The side of the city that the studio's flat map is seen from. Starboard is from the coast, looking
/// north-east; larboard is the opposite, from inland. Each has its own ground tiles and its
/// own pictures, because a painted picture is only right from one side.</summary>
public enum Side { Starboard, Larboard }

public static class Sides
{
    private const string Cookie = "side";

    /// <summary>Its name in addresses, files and the cookie.</summary>
    public static string Name(this Side side) => side.ToString().ToLowerInvariant();

    public static Side? Parse(string? name) =>
        Enum.GetValues<Side>().Cast<Side?>().FirstOrDefault(side => side!.Value.Name() == name);

    /// <summary>The side this player last chose.</summary>
    public static Side Preferred(HttpContext http) => Parse(http.Request.Cookies[Cookie]) ?? Side.Starboard;

    /// <summary>Remembers the choice, then sends the player back to the page they were on.</summary>
    public static void MapSides(this IEndpointRouteBuilder routes) =>
        routes.MapPost("/settings/side", async (HttpContext http) =>
        {
            var form = await http.Request.ReadFormAsync();
            if (Parse(form["side"]) is not { } side) return Results.BadRequest();
            http.Response.Cookies.Append(Cookie, side.Name(), new()
            {
                MaxAge = TimeSpan.FromDays(365), HttpOnly = true, SameSite = SameSiteMode.Lax, Secure = http.Request.IsHttps, IsEssential = true,
            });
            http.Response.Headers.Location = PageBefore(http);
            return Results.StatusCode(StatusCodes.Status303SeeOther);
        });

    /// <summary>Only ever a path on this site, whatever the Referer header says.</summary>
    private static string PageBefore(HttpContext http) =>
        Uri.TryCreate(http.Request.Headers.Referer, UriKind.Absolute, out var from)
        && from.Authority == http.Request.Host.Value && !from.AbsolutePath.StartsWith("//") ? from.PathAndQuery : "/studio";
}
