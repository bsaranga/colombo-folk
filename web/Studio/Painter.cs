using System.Collections.Concurrent;
using System.Diagnostics;
using System.Threading.Channels;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Studio;

public enum PaintingState { Waiting, Painting, Done, Failed }

/// <summary>How far a slot's pictures are. Message is the current step, what went wrong,
/// or what the script had to say at the end.</summary>
public sealed record Painting(PaintingState State, string Message, DateTimeOffset Since)
{
    public bool Busy => State is PaintingState.Waiting or PaintingState.Painting;
}

/// <summary>How a slot is painted: by the model on this computer, or by the agent, which
/// researches the place and has it painted through OpenRouter for money.</summary>
public enum PaintedBy { ThisComputer, Agent }

/// <summary>Paints slots with scripts/paint-slot.py or scripts/asset-agent.py, one at a time,
/// because the image model needs most of the computer. What is waiting is forgotten when the app stops.</summary>
public sealed class Painter(IWebHostEnvironment env, IOptions<StudioOptions> options, ILogger<Painter> log) : BackgroundService
{
    private readonly ConcurrentDictionary<string, Painting> _paintings = new();
    private readonly Channel<(string Slug, PaintedBy By)> _queue = Channel.CreateUnbounded<(string, PaintedBy)>();
    private readonly Lock _lock = new();

    public Painting? Of(string slug) => _paintings.GetValueOrDefault(slug);

    /// <summary>Does nothing if the slot is already waiting or being painted.</summary>
    public void Enqueue(string slug, PaintedBy by)
    {
        lock (_lock)
        {
            if (Of(slug) is { Busy: true }) return;
            Set(slug, PaintingState.Waiting, "Waiting for the painting before it");
            _queue.Writer.TryWrite((slug, by));
        }
    }

    /// <summary>Takes a slot's pictures off the map. Returns what went wrong, or null.</summary>
    public async Task<string?> RemoveAsync(string slug, CancellationToken stop)
    {
        var error = await RunAsync(options.Value.Script, ["--remove", slug], (_, _) => { }, stop);
        if (error is null) _paintings.TryRemove(slug, out _);
        return error;
    }

    protected override async Task ExecuteAsync(CancellationToken stop)
    {
        await foreach (var (slug, by) in _queue.Reader.ReadAllAsync(stop))
        {
            Set(slug, PaintingState.Painting, "Getting ready");
            string? error;
            var result = "";
            try
            {
                error = await RunAsync(by is PaintedBy.Agent ? options.Value.Agent : options.Value.Script, [slug], (kind, text) =>
                {
                    if (kind == "done") result = text;
                    else Set(slug, PaintingState.Painting, text);
                }, stop);
            }
            catch (Exception e) when (e is not OperationCanceledException)
            {
                error = e.Message;      // Python is not installed, for example
            }
            if (error is not null) log.LogError("Painting {Slug} failed: {Error}", slug, error);
            Set(slug, error is null ? PaintingState.Done : PaintingState.Failed, error ?? result);
        }
    }

    private void Set(string slug, PaintingState state, string message) => _paintings[slug] = new(state, message, DateTimeOffset.UtcNow);

    private async Task<string?> RunAsync(string file, string[] arguments, Action<string, string> report, CancellationToken stop)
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
        process.OutputDataReceived += (_, line) =>
        {
            if (line.Data?.Split(": ", 2) is [("step" or "done") and var kind, var text]) report(kind, text);
        };
        process.Start();
        process.BeginOutputReadLine();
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
