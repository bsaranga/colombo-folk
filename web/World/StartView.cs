namespace ColomboFolk.World;

/// <summary>What the map shows first: the "Start" section of appsettings.json. Width is
/// how many metres of ground reach across the screen on every device; the height follows
/// from the shape of the screen.</summary>
public sealed class StartView
{
    public double Lat { get; set; }
    public double Lon { get; set; }
    public double Width { get; set; }

    /// <summary>Metres straight across the screen in map units. That direction is
    /// south-east on the ground, where the projection stretches a metre to 1.22 units.</summary>
    public static double ToMapWidth(double metres) => metres * Math.Sqrt(2) * Ground.Across;
}
