using System.Globalization;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

/// <summary>What is known about some land, in words.</summary>
public static class LandFacts
{
    public static string Of(IReadOnlyCollection<Plot> plots)
    {
        if (plots.Count == 0) return "No plots.";
        var parcels = plots.Sum(p => p.Parcels.Count);
        var land = $"{Count(plots.Count, "plot")}, {Area(plots.Sum(p => p.Area))}";
        if (parcels == 0) return $"{land}. Not divided into parcels.";
        var divided = plots.Sum(p => p.Parcels.Sum(AreaOf));
        return $"{land}. {Count(parcels, "parcel")}, {Area(divided / parcels)} on average, on {Math.Round(100 * divided / plots.Sum(p => p.Area))}% of the land.";
    }

    public static string Count(int number, string thing) => $"{number.ToString("N0", CultureInfo.InvariantCulture)} {thing}{(number == 1 ? "" : "s")}";

    public static string Area(double metres) => metres < 10_000
        ? string.Create(CultureInfo.InvariantCulture, $"{metres:N0} m²")
        : string.Create(CultureInfo.InvariantCulture, $"{metres / 10_000:N1} hectares");

    private static double AreaOf(double[][] outline) => Outline.Area([.. outline.Select(c => new Ground(c[0], c[1]))]);
}

/// <summary>Missing: nothing has been measured yet.</summary>
public sealed record DistrictList(bool Missing, string Facts, IReadOnlyList<Link> Districts)
{
    public static DistrictList From(LandOffice office)
    {
        if (office.Land is not { } land) return new(true, "", []);
        var of = land.Plots.ToLookup(p => p.District);
        return new(false, LandFacts.Of(land.Plots), [.. office.Plan.Districts.OrderBy(d => d.Name).Select(d =>
        {
            var (plots, parcels) = (of[d.Slug].Count(), of[d.Slug].Sum(p => p.Parcels.Count));
            return new Link(d.Name, $"/studio/land/{d.Slug}", parcels == 0 ? LandFacts.Count(plots, "plot") : LandFacts.Count(parcels, "parcel"));
        })]);
    }
}

/// <summary>The form for one district. Href is empty for one that has not been saved yet; Suggested are
/// the boundaries on the map that it can start from.</summary>
public sealed record DistrictPanel(
    string Heading, string Action, string Href, string Slug, DistrictForm Form, string Facts, bool Divided, IReadOnlyList<string> Problems, IReadOnlyList<Link> Suggested, IReadOnlyList<Suburb> Suburbs)
{
    public static DistrictPanel New(DistrictForm form, LandOffice office, IReadOnlyList<string>? problems = null) => new(
        "New district", "/studio/land", "", "", form, "", false, problems ?? [],
        [.. (office.Land?.Suggested ?? []).Where(s => office.Plan.Find(District.SlugOf(s.Name)) is null).Select(s => new Link(s.Name, $"/studio/land/new?from={Uri.EscapeDataString(s.Name)}"))], []);

    public static DistrictPanel Of(District district, DistrictForm form, LandOffice office, WorldMap world, IReadOnlyList<string>? problems = null) => new(
        district.Name, $"/studio/land/{district.Slug}", $"/studio/land/{district.Slug}", district.Slug, form,
        LandFacts.Of([.. (office.Land?.Plots ?? []).Where(p => p.District == district.Slug)]), district.Parcels is not null, problems ?? [], [],
        [.. world.Suburbs.Where(s => s.District == district.Slug).OrderBy(s => s.Name, StringComparer.Ordinal)]);
}

public sealed record PlotChoice(string Value, string Text, bool Chosen);

public sealed record PlotPanel(
    string Id, string Facts, Link? District, IReadOnlyList<string> Landmarks, IReadOnlyList<PlotChoice> Choices, string Front, string Depth, string? Problem)
{
    public static PlotPanel Of(Plot plot, LandOffice office, string? problem = null, string? choice = null, string? front = null, string? depth = null)
    {
        var (plan, district) = (office.Plan, office.Plan.Find(plot.District));
        var exception = plan.Plots.TryGetValue(plot.Id, out var own);
        choice ??= !exception ? "district" : own is null ? "open" : "own";
        var size = own ?? district?.Parcels ?? new(10, 25);
        var rest = district is null ? "No parcels until it is in a district"
            : district.Parcels is { } parcels ? $"Like the rest of {district.Name}, {parcels.Text}" : $"Like the rest of {district.Name}, not divided";
        return new(plot.Id,
            $"{LandFacts.Area(plot.Area)}. " + (plot.Parcels.Count == 0 ? "No parcels." : $"{LandFacts.Count(plot.Parcels.Count, "parcel")}."),
            district is null ? null : new(district.Name, $"/studio/land/{district.Slug}"),
            [.. plot.Kept.Select(k => k.Name).Distinct()],
            [new("district", rest, choice == "district"), new("own", "Parcels of its own size", choice == "own"), new("open", "Keep it open, without parcels", choice == "open")],
            front ?? size.Front.ToString("0.#", CultureInfo.InvariantCulture), depth ?? size.Depth.ToString("0.#", CultureInfo.InvariantCulture), problem);
    }
}
