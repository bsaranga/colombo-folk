using System.Globalization;
using ColomboFolk.World;

namespace ColomboFolk.Studio;

/// <summary>Questions about a shape drawn on the map, given as its corners.</summary>
public static class Outline
{
    /// <summary>Corners written as "lat lon, lat lon, ...". Null if the text is not a list of positions.</summary>
    public static IReadOnlyList<(double Lat, double Lon)>? Parse(string text)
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

    public static bool CrossesItself(IReadOnlyList<Ground> points)
    {
        for (var i = 0; i < points.Count; i++)
            for (var j = i + 2; j < points.Count; j++)
            {
                if (i == 0 && j == points.Count - 1) continue;   // these two share a corner
                var (a, b, c, d) = (points[i], points[i + 1], points[j], points[(j + 1) % points.Count]);
                if (Cross(a, b, c) * Cross(a, b, d) < 0 && Cross(c, d, a) * Cross(c, d, b) < 0) return true;
            }
        return false;
    }

    /// <summary>In square metres.</summary>
    public static double Area(IReadOnlyList<Ground> points) =>
        Math.Abs(points.Select((p, i) => Cross(points[0], p, points[(i + 1) % points.Count])).Sum()) / 2;

    private static double Cross(Ground a, Ground b, Ground c) => (b.East - a.East) * (c.North - a.North) - (b.North - a.North) * (c.East - a.East);
}
