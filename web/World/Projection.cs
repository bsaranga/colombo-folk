namespace ColomboFolk.World;

/// <summary>A point in metres east and north of the map origin.</summary>
public readonly record struct Ground(double East, double North);

/// <summary>GPS position to metres from the map origin (UTM zone 44N). The same formulas
/// as scripts/geo_transform.py and wwwroot/js/studio/projection.js: change all three together.</summary>
public sealed class Projection(double originE, double originN)
{
    private const double A = 6378137, F = 1 / 298.257223563, K0 = 0.9996, Lon0 = 81, FalseEasting = 500000;
    private const double E2 = 2 * F - F * F, E4 = E2 * E2, E6 = E4 * E2, Ep2 = E2 / (1 - E2);

    public Ground ToGround(double lat, double lon)
    {
        var phi = double.DegreesToRadians(lat);
        var (sin, cos) = Math.SinCos(phi);
        var tan = sin / cos;
        var n = A / Math.Sqrt(1 - E2 * sin * sin);
        var t = tan * tan;
        var c = Ep2 * cos * cos;
        var a = double.DegreesToRadians(lon - Lon0) * cos;
        var m = A * ((1 - E2 / 4 - 3 * E4 / 64 - 5 * E6 / 256) * phi
            - (3 * E2 / 8 + 3 * E4 / 32 + 45 * E6 / 1024) * Math.Sin(2 * phi)
            + (15 * E4 / 256 + 45 * E6 / 1024) * Math.Sin(4 * phi)
            - 35 * E6 / 3072 * Math.Sin(6 * phi));
        var easting = FalseEasting + K0 * n * (a + (1 - t + c) * Math.Pow(a, 3) / 6
            + (5 - 18 * t + t * t + 72 * c - 58 * Ep2) * Math.Pow(a, 5) / 120);
        var northing = K0 * (m + n * tan * (a * a / 2 + (5 - t + 9 * c + 4 * c * c) * Math.Pow(a, 4) / 24
            + (61 - 58 * t + t * t + 600 * c - 330 * Ep2) * Math.Pow(a, 6) / 720));
        return new(easting - originE, northing - originN);
    }
}
