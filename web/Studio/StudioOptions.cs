namespace ColomboFolk.Studio;

/// <summary>Settings of the studio: the optional "Studio" section of appsettings.json.
/// Paths are relative to the web folder.</summary>
public sealed class StudioOptions
{
    public string Python { get; set; } = "python3";
    public string Districts { get; set; } = "../data/districts.json";
    public string Hotspots { get; set; } = "../data/hotspots.json";
    public string Land { get; set; } = "Data/land.json";
    public string LandScript { get; set; } = "../scripts/generate-land.py";
}
