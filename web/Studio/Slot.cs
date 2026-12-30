using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

/// <summary>A place on the map set aside for an asset, and the prompt that says what goes
/// there. Corners run round the outline as "lat lon"; the side from the first to the second
/// is the front. Kind is one of <see cref="SlotForm.Kinds"/>.</summary>
public sealed record Slot(string Slug, string Name, string Kind, string About, double Height, IReadOnlyList<(double Lat, double Lon)> Corners, string Prompt)
{
    public string CornersText => string.Join(", ", Corners.Select(c => string.Create(CultureInfo.InvariantCulture, $"{c.Lat:F7} {c.Lon:F7}")));
    public string HeightText => Height.ToString("0.#", CultureInfo.InvariantCulture);

    public string ToMarkdown() => $"""
        ---
        name: {Name}
        kind: {Kind}
        about: {About}
        height: {HeightText}
        corners: {CornersText}
        ---

        {Prompt}

        """;

    public static Slot Parse(string slug, string markdown)
    {
        var file = Regex.Match(markdown.ReplaceLineEndings("\n"), @"\A---\n(.*?)\n---\n(.*)\z", RegexOptions.Singleline);
        if (!file.Success) throw new InvalidDataException($"data/slots/{slug}.md does not start with a --- block.");
        var head = file.Groups[1].Value.Split('\n').Select(line => line.Split(": ", 2)).Where(pair => pair.Length == 2)
            .ToDictionary(pair => pair[0].Trim(), pair => pair[1].Trim());
        string Value(string key) => head.GetValueOrDefault(key) ?? throw new InvalidDataException($"data/slots/{slug}.md has no '{key}'.");
        if (!double.TryParse(Value("height"), CultureInfo.InvariantCulture, out var height) || ParseCorners(Value("corners")) is not { } corners)
            throw new InvalidDataException($"data/slots/{slug}.md has a height or corners that cannot be read.");
        return new(slug, Value("name"), Value("kind"), Value("about"), height, corners, file.Groups[2].Value.Trim());
    }

    /// <summary>Null if the text is not a list of positions.</summary>
    public static IReadOnlyList<(double Lat, double Lon)>? ParseCorners(string text)
    {
        var corners = new List<(double, double)>();
        foreach (var corner in text.Split(',', StringSplitOptions.RemoveEmptyEntries))
        {
            var numbers = corner.Split(' ', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            if (numbers.Length != 2 || !double.TryParse(numbers[0], CultureInfo.InvariantCulture, out var lat)
                || !double.TryParse(numbers[1], CultureInfo.InvariantCulture, out var lon) || !double.IsFinite(lat) || !double.IsFinite(lon)) return null;
            corners.Add((lat, lon));
        }
        return corners;
    }

    public static string SlugOf(string name)
    {
        var plain = new StringBuilder();
        foreach (var c in name.Normalize(NormalizationForm.FormD).ToLowerInvariant().Replace("'", "").Replace("’", ""))
            if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark) plain.Append(c is >= 'a' and <= 'z' or >= '0' and <= '9' ? c : '-');
        return Regex.Replace(plain.ToString(), "-+", "-").Trim('-');
    }
}

/// <summary>What was typed and drawn, kept as text so that it can be shown again with what is wrong with it.</summary>
public sealed record SlotForm(string Name, string Kind, string About, string Height, string Corners, string Prompt)
{
    public static readonly IReadOnlyList<(string Value, string Text)> Kinds =
        [("building", "Building"), ("landmark", "Landmark, with its name on the map"), ("other", "Other: a garden, pond, monument…")];

    public static readonly SlotForm Empty = new("", "building", "", "12", "", "");

    public static SlotForm From(Slot slot) => new(slot.Name, slot.Kind, slot.About, slot.HeightText, slot.CornersText, slot.Prompt);

    public static SlotForm From(IFormCollection form)
    {
        string Line(string key) => Regex.Replace(form[key].ToString(), @"\s+", " ").Trim();
        return new(Line("name"), Line("kind"), Line("about"), Line("height"), Line("corners"), form["prompt"].ToString().ReplaceLineEndings("\n").Trim());
    }

    /// <summary>The slot, or what has to be put right first. The agent can do without a prompt.</summary>
    public (Slot? Slot, IReadOnlyList<string> Problems) Check(string? slug, WorldMap world, bool promptNeeded = true)
    {
        var problems = new List<string>();
        if (Name.Length is 0 or > 60 || Slot.SlugOf(Name).Length == 0) problems.Add("Give it a name of at most 60 characters.");
        if (Kinds.All(k => k.Value != Kind)) problems.Add("Choose what kind of thing it is.");
        if (About.Length is 0 or > 120) problems.Add("Describe it to players in at most 120 characters.");
        if (Prompt.Length > 1500 || Prompt.Length < 10 && (promptNeeded || Prompt.Length > 0)) problems.Add("Write a prompt of 10 to 1500 characters.");
        if (!double.TryParse(Height, CultureInfo.InvariantCulture, out var height) || height is not (>= 1 and <= 400)) problems.Add("The height must be from 1 to 400 metres.");
        var corners = Slot.ParseCorners(Corners) ?? [];
        if (OutlineProblem(corners, world) is { } problem) problems.Add(problem);
        return problems.Count > 0 ? (null, problems) : (new(slug ?? Slot.SlugOf(Name), Name, Kind, About, height, corners, Prompt), problems);
    }

    private static string? OutlineProblem(IReadOnlyList<(double Lat, double Lon)> corners, WorldMap world)
    {
        if (corners.Count < 3) return "Draw the slot on the map.";
        if (corners.Count > 24) return "The slot can have at most 24 corners.";
        if (corners.Any(c => c.Lat is < 6 or > 8 || c.Lon is < 79 or > 81)) return "The slot has to be in Colombo.";
        var points = corners.Select(c => world.Projection.ToGround(c.Lat, c.Lon)).ToList();
        var bounds = world.From(Side.Starboard).Bounds;
        if (points.Select(p => p.ToWorld()).Any(p => p.X < bounds[0] || p.X > bounds[0] + bounds[2] || p.Y < bounds[1] || p.Y > bounds[1] + bounds[3]))
            return "The slot has to be on the map.";
        double Cross(Ground a, Ground b, Ground c) => (b.East - a.East) * (c.North - a.North) - (b.North - a.North) * (c.East - a.East);
        for (var i = 0; i < points.Count; i++)
            for (var j = i + 2; j < points.Count; j++)
            {
                if (i == 0 && j == points.Count - 1) continue;   // these two share a corner
                var (a, b, c, d) = (points[i], points[i + 1], points[j], points[(j + 1) % points.Count]);
                if (Cross(a, b, c) * Cross(a, b, d) < 0 && Cross(c, d, a) * Cross(c, d, b) < 0) return "The outline of the slot crosses itself.";
            }
        var area = Math.Abs(points.Select((p, i) => Cross(points[0], p, points[(i + 1) % points.Count])).Sum()) / 2;
        var reach = points.Max(a => points.Max(b => double.Hypot(a.East - b.East, a.North - b.North)));
        if (area < 20 || reach > 500) return "The slot has to cover at least 20 square metres and be at most 500 metres long.";
        return null;
    }
}
