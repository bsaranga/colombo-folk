using System.Globalization;
using System.Text.RegularExpressions;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Rendering;

/// <summary>The "Map" section of appsettings.json. The "day" scheme names every colour;
/// the others list only what they change.</summary>
public sealed partial class ColourOptions
{
    public const string Base = "day";

    /// <summary>The scheme in use.</summary>
    public string Scheme { get; set; } = Base;
    public Dictionary<string, ColourScheme> Schemes { get; set; } = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>The scheme in use as CSS custom properties. Safe to print as it is: Check
    /// has made sure every name is known and every value is a plain hex colour.</summary>
    public string ToCss()
    {
        var chosen = Schemes[Scheme];
        var colours = Schemes[Base].Colours.Select(c => $"--map-{c.Key}:{chosen.Colours.GetValueOrDefault(c.Key, c.Value)}");
        return $":root{{{string.Join(';', colours)}}}";
    }

    /// <summary>Throws with every mistake listed, so a typo stops the app from starting.</summary>
    public bool Check()
    {
        var problems = new List<string>();
        if (!Schemes.TryGetValue(Base, out var day))
            problems.Add($"there is no '{Base}' scheme");
        if (!Schemes.ContainsKey(Scheme))
            problems.Add($"there is no scheme called '{Scheme}' (have: {string.Join(", ", Schemes.Keys)})");
        foreach (var (name, scheme) in Schemes)
            problems.AddRange(scheme.Problems(day?.Colours).Select(p => $"{name}: {p}"));
        return problems.Count == 0 ? true
            : throw new OptionsValidationException("Map", typeof(ColourOptions), problems.Select(p => $"appsettings.json, Map: {p}"));
    }
}

public sealed partial class ColourScheme
{
    // How bright a colour must be for the map to still look like daytime.
    private static readonly Dictionary<string, double> Daylight = new()
    {
        ["land"] = .8, ["bare"] = .8, ["paved"] = .75, ["sand"] = .8,
        ["sea"] = .55, ["shallow"] = .55, ["shore"] = .55, ["inland"] = .55,
        ["park"] = .55, ["wood"] = .55, ["wetland"] = .55, ["pitch"] = .55,
    };

    public Dictionary<string, string> Colours { get; set; } = new(StringComparer.OrdinalIgnoreCase);

    public IEnumerable<string> Problems(IReadOnlyDictionary<string, string>? known)
    {
        foreach (var (name, colour) in Colours)
        {
            if (known is not null && !known.ContainsKey(name))
                yield return $"'{name}' is not a map colour";
            else if (!Hex().IsMatch(colour))
                yield return $"'{name}' is '{colour}', which is not a colour like #3f9db0";
            else if (Daylight.TryGetValue(name, out var least) && Value(colour) < least)
                yield return $"'{name}' is {colour}, too dark for daylight (brightness {Value(colour):P0}, needs {least:P0})";
        }
    }

    /// <summary>The V of HSV, 0 to 1.</summary>
    private static double Value(string hex) =>
        new[] { 1, 3, 5 }.Max(i => int.Parse(hex.AsSpan(i, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture)) / 255.0;

    [GeneratedRegex("^#[0-9a-fA-F]{6}$")]
    private static partial Regex Hex();
}
