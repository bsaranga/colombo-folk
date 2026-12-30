namespace ColomboFolk.Buildings;

/// <summary>Reads the catalog, and in development reads it again when its files change, so
/// that what the studio paints appears without a restart.</summary>
public sealed class CatalogSource(IWebHostEnvironment env)
{
    private readonly string _folder = Path.Combine(env.ContentRootPath, "Data");
    private readonly Lock _lock = new();
    private (DateTime Buildings, DateTime Sprites) _read;
    private BuildingCatalog? _catalog;

    public BuildingCatalog Current
    {
        get
        {
            if (_catalog is { } known && !env.IsDevelopment()) return known;
            lock (_lock)
            {
                var now = (File.GetLastWriteTimeUtc(Path.Combine(_folder, "buildings.json")), File.GetLastWriteTimeUtc(Path.Combine(_folder, "sprites.json")));
                if (_catalog is null || now != _read) (_catalog, _read) = (BuildingCatalog.Load(_folder), now);
                return _catalog;
            }
        }
    }
}
