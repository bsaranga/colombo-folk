using System.Collections.Concurrent;
using System.Text.Encodings.Web;
using Fluid;
using Fluid.Values;
using Microsoft.Extensions.FileProviders;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Rendering;

/// <summary>Renders Views/*.liquid. Output is HTML-escaped unless a template says "| raw".</summary>
public sealed class ViewRenderer
{
    private readonly FluidParser _parser = new();
    private readonly TemplateOptions _options;
    private readonly PhysicalFileProvider _views;
    private readonly IOptionsMonitor<ColourOptions> _colours;
    private readonly Assets _assets;
    private readonly bool _cache;
    private readonly ConcurrentDictionary<string, IFluidTemplate> _templates = new();

    public ViewRenderer(IWebHostEnvironment env, IOptionsMonitor<ColourOptions> colours, Assets assets)
    {
        _colours = colours;
        _assets = assets;
        _views = new PhysicalFileProvider(Path.Combine(env.ContentRootPath, "Views"));
        _cache = !env.IsDevelopment();   // in development, edits show on refresh
        _options = new TemplateOptions
        {
            FileProvider = _views,
            // Safe because templates are written by us, never by players.
            MemberAccessStrategy = UnsafeMemberAccessStrategy.Instance,
        };
        _options.Filters.AddFilter("asset", (path, _, _) => new StringValue(assets.Url(path.ToStringValue())));
    }

    public async Task<string> RenderAsync(string view, object? model, string title, string? layout)
    {
        var body = await RenderOneAsync(view, new() { ["model"] = model, ["title"] = title });
        return layout is null
            ? body
            : await RenderOneAsync(layout, new() { ["content"] = body, ["title"] = title, ["colours"] = _colours.CurrentValue.ToCss(), ["modules"] = _assets.Modules() });
    }

    private async Task<string> RenderOneAsync(string view, Dictionary<string, object?> values)
    {
        var template = _cache ? _templates.GetOrAdd(view, Load) : Load(view);
        var context = new TemplateContext(_options);
        foreach (var (name, value) in values) context.SetValue(name, value);
        return await template.RenderAsync(context, HtmlEncoder.Default);
    }

    private IFluidTemplate Load(string view)
    {
        using var reader = new StreamReader(_views.GetFileInfo(view + ".liquid").CreateReadStream());
        return _parser.TryParse(reader.ReadToEnd(), out var template, out var error)
            ? template
            : throw new InvalidOperationException($"View '{view}' failed to parse: {error}");
    }
}
