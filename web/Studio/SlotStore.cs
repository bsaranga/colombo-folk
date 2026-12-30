using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Studio;

/// <summary>Settings of the studio: the optional "Studio" section of appsettings.json.
/// Paths are relative to the web folder.</summary>
public sealed class StudioOptions
{
    public string Slots { get; set; } = "../data/slots";
    public string Script { get; set; } = "../scripts/paint-slot.py";
    public string Agent { get; set; } = "../scripts/asset-agent.py";
    public string Python { get; set; } = "python3";
}

/// <summary>A photo the agent found: its title, the web page it is on, and who made it.</summary>
public sealed record Reference(string Title, string Page, string Licence, string Credit)
{
    // The address comes from the internet: only ever link to web pages.
    public string Href => Page.StartsWith("https://") || Page.StartsWith("http://") ? Page : "";
}

/// <summary>The slots, one Markdown file each. There is no database yet.</summary>
public sealed class SlotStore(IWebHostEnvironment env, IOptions<StudioOptions> options)
{
    private readonly string _folder = Path.GetFullPath(options.Value.Slots, env.ContentRootPath);

    public IReadOnlyList<Slot> All() => !Directory.Exists(_folder) ? [] :
        [.. Directory.EnumerateFiles(_folder, "*.md").Select(file => Slot.Parse(Path.GetFileNameWithoutExtension(file), File.ReadAllText(file))).OrderBy(s => s.Name)];

    public Slot? Find(string slug) => IsSlug(slug) && File.Exists(PathOf(slug)) ? Slot.Parse(slug, File.ReadAllText(PathOf(slug))) : null;

    public void Save(Slot slot)
    {
        Directory.CreateDirectory(_folder);
        File.WriteAllText(PathOf(slot.Slug) + ".new", slot.ToMarkdown());
        File.Move(PathOf(slot.Slug) + ".new", PathOf(slot.Slug), overwrite: true);
    }

    public void Delete(string slug)
    {
        if (IsSlug(slug)) File.Delete(PathOf(slug));
    }

    /// <summary>The template drawn for the image model, or null before the first painting.</summary>
    public string? Template(string slug, string side)
    {
        var path = Path.Combine(_folder, "work", slug, $"{side}-template.png");
        return IsSlug(slug) && File.Exists(path) ? path : null;
    }

    /// <summary>The photos the agent painted from, or none.</summary>
    public IReadOnlyList<Reference> References(string slug)
    {
        var path = Path.Combine(_folder, "work", slug, "references.json");
        return IsSlug(slug) && File.Exists(path) ? JsonSerializer.Deserialize<List<Reference>>(File.ReadAllText(path), JsonSerializerOptions.Web) ?? [] : [];
    }

    private string PathOf(string slug) => Path.Combine(_folder, slug + ".md");

    // Also keeps addresses such as "../secrets" away from the file system.
    private static bool IsSlug(string slug) => Regex.IsMatch(slug, @"\A[a-z0-9]+(-[a-z0-9]+)*\z");
}
