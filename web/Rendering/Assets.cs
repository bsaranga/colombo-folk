using System.Collections.Concurrent;
using System.Security.Cryptography;
using Microsoft.Extensions.FileProviders;

namespace ColomboFolk.Rendering;

/// <summary>Addresses of files in wwwroot that change whenever the file does, such as
/// /map/0/0-0.svg?v=3fa91c02. Browsers may therefore keep them for good.</summary>
public sealed class Assets(IWebHostEnvironment env)
{
    private readonly ConcurrentDictionary<string, (DateTimeOffset Modified, string Hash)> _hashes = new();
    private readonly bool _watch = env.IsDevelopment();   // files only change under a running app in development

    public string Url(string path) => $"{path}?v={Version(path) ?? throw new FileNotFoundException($"wwwroot has no {path}")}";

    /// <summary>Short hash of the file's content, or null if there is no such file.</summary>
    public string? Version(string path)
    {
        if (!_watch && _hashes.TryGetValue(path, out var known)) return known.Hash;
        var file = env.WebRootFileProvider.GetFileInfo(path);
        if (!file.Exists) return null;
        if (_hashes.TryGetValue(path, out known) && known.Modified == file.LastModified) return known.Hash;
        var hash = Hash(file);
        _hashes[path] = (file.LastModified, hash);
        return hash;
    }

    private static string Hash(IFileInfo file)
    {
        using var content = file.CreateReadStream();
        return Convert.ToHexStringLower(SHA256.HashData(content))[..10];
    }
}

public static class AssetCaching
{
    /// <summary>Lets browsers keep a file for good when it was asked for by its current
    /// version. Any other request is checked with the server each time.</summary>
    public static void UsePermanentAssetCaching(this WebApplication app)
    {
        var assets = app.Services.GetRequiredService<Assets>();
        app.Use((http, next) =>
        {
            if (http.Request.Query["v"] is [{ Length: > 0 } version] && http.Request.Path.Value is { } path)
                http.Response.OnStarting(() =>
                {
                    if (http.Response.StatusCode is 200 or 206 or 304 && assets.Version(path) == version)
                        http.Response.Headers.CacheControl = "public, max-age=31536000, immutable";
                    return Task.CompletedTask;
                });
            return next(http);
        });
    }
}
