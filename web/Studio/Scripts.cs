using System.Diagnostics;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Studio;

/// <summary>Runs the project's Python scripts.</summary>
public sealed class Scripts(IWebHostEnvironment env, IOptions<StudioOptions> options)
{
    /// <summary>Returns what went wrong, or null.</summary>
    public async Task<string?> RunAsync(string file, string[] arguments, CancellationToken stop)
    {
        var script = Path.GetFullPath(file, env.ContentRootPath);
        using var process = new Process
        {
            StartInfo = new(options.Value.Python, ["-u", script, .. arguments])
            {
                WorkingDirectory = Path.GetDirectoryName(script)!, RedirectStandardOutput = true, RedirectStandardError = true,
                Environment = { ["PYTHONDONTWRITEBYTECODE"] = "1" },
            },
        };
        process.Start();
        process.BeginOutputReadLine();      // read, so that a script that prints a lot does not get stuck
        try
        {
            var errors = await process.StandardError.ReadToEndAsync(stop);
            await process.WaitForExitAsync(stop);
            return process.ExitCode == 0 ? null : errors.Trim().Split('\n').LastOrDefault() is { Length: > 0 } last ? last : "The script failed without saying why.";
        }
        finally
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
        }
    }
}
