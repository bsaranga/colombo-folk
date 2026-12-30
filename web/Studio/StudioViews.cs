using System.Globalization;
using ColomboFolk.Buildings;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

public sealed record SlotLink(string Name, string Href, string Note);

public sealed record SlotList(IReadOnlyList<SlotLink> Slots)
{
    public static SlotList From(IReadOnlyList<Slot> slots, Painter painter) =>
        new([.. slots.Select(s => new SlotLink(s.Name, $"/studio/{s.Slug}", painter.Of(s.Slug) is { Busy: true } p ? p.Message : s.About))]);
}

public sealed record KindChoice(string Value, string Text, bool Chosen);

/// <summary>Reload: the painting has just finished, so the map has to be fetched again.</summary>
public sealed record ProgressView(string Href, string Text, bool Busy, bool Failed, bool Reload)
{
    public static ProgressView Of(string slug, Painter painter, bool asked = false) => painter.Of(slug) switch
    {
        { Busy: true } p => new($"/studio/{slug}", $"{p.Message}…", true, false, false),
        { State: PaintingState.Failed } p => new($"/studio/{slug}", $"That did not work. {p.Message}", false, true, asked),
        { } p => new($"/studio/{slug}", $"Finished: both sides are on the map. {p.Message}".Trim(), false, false, asked),
        null => new($"/studio/{slug}", "", false, false, asked),
    };
}

/// <summary>The form for one slot. Href is empty for one that has not been saved yet.</summary>
public sealed record SlotPanel(string Heading, string Action, string Href, SlotForm Form, IReadOnlyList<KindChoice> Kinds, IReadOnlyList<string> Problems,
    ProgressView? Progress, bool OnMap, IReadOnlyList<string> Templates, IReadOnlyList<Reference> References)
{
    public bool Busy => Progress is { Busy: true };

    public static SlotPanel New(SlotForm form, IReadOnlyList<string>? problems = null) =>
        new("New slot", "/studio", "", form, KindsFor(form), problems ?? [], null, false, [], []);

    public static SlotPanel Of(Slot slot, SlotForm form, SlotStore slots, Painter painter, BuildingCatalog buildings, IReadOnlyList<string>? problems = null) => new(
        slot.Name, $"/studio/{slot.Slug}", $"/studio/{slot.Slug}", form, KindsFor(form), problems ?? [],
        ProgressView.Of(slot.Slug, painter), buildings.Find(slot.Slug) is not null,
        [.. Enum.GetValues<Side>().Select(side => side.Name()).Where(side => slots.Template(slot.Slug, side) is not null)], slots.References(slot.Slug));

    private static IReadOnlyList<KindChoice> KindsFor(SlotForm form) => [.. SlotForm.Kinds.Select(k => new KindChoice(k.Value, k.Text, k.Value == form.Kind))];
}

/// <summary>A saved slot drawn on the map: its outline on the ground and at its full height.</summary>
public sealed record SlotMarker(string Name, string Href, string Ground, string Top)
{
    public static SlotMarker From(Slot slot, Side side, Projection projection)
    {
        string Points(double height) => string.Join(' ', slot.Corners.Select(c => projection.ToGround(c.Lat, c.Lon).From(side).ToWorld())
            .Select(p => string.Create(CultureInfo.InvariantCulture, $"{p.X:F2},{p.Y - height * World.Ground.Rise:F2}")));
        return new(slot.Name, $"/studio/{slot.Slug}", Points(0), Points(slot.Height));
    }
}
