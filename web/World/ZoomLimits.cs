namespace ColomboFolk.World;

/// <summary>How far players can zoom: the "Zoom" section of appsettings.json. Closest is
/// the fewest metres of ground across the screen. Farthest is the share of the whole map
/// on screen when zoomed all the way out.</summary>
public sealed class ZoomLimits
{
    public double Closest { get; set; }
    public double Farthest { get; set; }
}
