namespace ColomboCommons.Rendering;

/// <summary>What an endpoint returns to send HTML. It is rendered fully before anything
/// is written, so a template error becomes a clean 500 rather than half a page.</summary>
public sealed class Page : IResult
{
    private readonly string _view;
    private readonly object? _model;
    private readonly string _title;
    private readonly string? _layout;
    private readonly int _statusCode;

    private Page(string view, object? model, string title, string? layout, int statusCode) =>
        (_view, _model, _title, _layout, _statusCode) = (view, model, title, layout, statusCode);

    public static Page View(string view, object? model = null, string title = "Colombo Commons", int statusCode = 200) =>
        new(view, model, title, "_layout", statusCode);

    /// <summary>The view alone, for htmx to swap in.</summary>
    public static Page Fragment(string view, object? model, string title) => new(view, model, title, null, 200);

    public async Task ExecuteAsync(HttpContext http)
    {
        var renderer = http.RequestServices.GetRequiredService<ViewRenderer>();
        var html = await renderer.RenderAsync(_view, _model, _title, _layout);
        http.Response.StatusCode = _statusCode;
        http.Response.ContentType = "text/html; charset=utf-8";
        await http.Response.WriteAsync(html, http.RequestAborted);
    }
}
