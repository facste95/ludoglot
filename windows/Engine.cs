using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace Ludoglot;

/// <summary>The shared Python core, in a child process that answers with one JSON line each.</summary>
public sealed class Engine : IDisposable
{
    private readonly Process process;
    private readonly IDisposable? job;
    private readonly ConcurrentDictionary<int, TaskCompletionSource<JsonObject>> pending = new();
    private readonly SemaphoreSlim writing = new(1);
    private volatile bool closed;
    private int last;

    /// <summary>The process ended without being asked to.</summary>
    public event Action? Failed;

    /// <param name="bind">Ties the process, and those it starts, to the life of the app.</param>
    public Engine(string python, string bridge, Func<Process, IDisposable>? bind = null)
    {
        var start = new ProcessStartInfo(python)
        {
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            StandardInputEncoding = new UTF8Encoding(false),
            StandardOutputEncoding = Encoding.UTF8,
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        foreach (var argument in new[] { "-I", "-B", "-S", "-u", "-X", "utf8", bridge })
            start.ArgumentList.Add(argument);
        // Nothing else is inherited: no API keys and no options of other programs.
        string[] kept = ["SYSTEMROOT", "LOCALAPPDATA", "USERPROFILE", "TEMP", "TMP", "HOME"];
        var values = kept.Select(name => (name, Environment.GetEnvironmentVariable(name))).ToList();
        start.Environment.Clear();
        foreach (var (name, value) in values)
            if (value is not null) start.Environment[name] = value;

        process = Process.Start(start) ?? throw new InvalidOperationException("No engine");
        // The core starts no process before its first command, so none can escape.
        try
        {
            job = bind?.Invoke(process);
            _ = Task.Run(Receive);
        }
        catch
        {
            Dispose();
            throw;
        }
    }

    public async Task<JsonObject> Send(string command, JsonObject? data = null)
    {
        var id = Interlocked.Increment(ref last);
        var answer = new TaskCompletionSource<JsonObject>(TaskCreationOptions.RunContinuationsAsynchronously);
        pending[id] = answer;
        var message = data ?? [];
        message["id"] = id;
        message["cmd"] = command;
        await writing.WaitAsync();
        try
        {
            if (closed) throw new IOException("The engine is closed");
            await process.StandardInput.WriteAsync(message.ToJsonString() + "\n");
            await process.StandardInput.FlushAsync();
        }
        catch (Exception error) when (error is IOException or ObjectDisposedException)
        {
            pending.TryRemove(id, out _);
            throw new IOException("The engine is closed", error);
        }
        finally
        {
            writing.Release();
        }
        return await answer.Task;
    }

    internal static async Task<JsonObject> PollUntil(JsonObject reply, Func<JsonObject, bool> done,
        Func<bool> current, Func<Task<JsonObject>> status, TimeSpan delay, TimeSpan limit)
    {
        var clock = Stopwatch.StartNew();
        while (current() && reply["ok"]?.GetValue<bool>() == true && !done(reply))
        {
            await Task.Delay(delay);
            if (!current()) break;
            var left = limit - clock.Elapsed;
            if (left <= TimeSpan.Zero) throw new TimeoutException();
            reply = await status().WaitAsync(left);
        }
        return reply;
    }

    private async Task Receive()
    {
        try
        {
            while (await process.StandardOutput.ReadLineAsync() is { } line)
            {
                if (JsonNode.Parse(line) is JsonObject reply && reply["id"]?.GetValue<int>() is { } id
                    && pending.TryRemove(id, out var answer))
                    answer.SetResult(reply);
            }
        }
        catch (Exception error) when (error is IOException or JsonException or ObjectDisposedException
            or InvalidOperationException or FormatException)
        {
            // An unreadable answer cannot be matched to its request. The session is lost.
        }
        var asked = closed;
        closed = true;
        foreach (var id in pending.Keys)
            if (pending.TryRemove(id, out var answer))
                answer.TrySetException(new IOException("The engine is closed"));
        if (!asked) Failed?.Invoke();
    }

    /// <summary>Lets the last command, such as a save, reach the engine before the end.</summary>
    public void Dispose()
    {
        closed = true;
        try
        {
            try { process.StandardInput.Close(); }
            catch (IOException) { }  // A broken pipe does not mean the child has exited.
            if (!process.WaitForExit(3000))
            {
                process.Kill(entireProcessTree: true);
                process.WaitForExit(3000);
            }
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException) { }
        finally
        {
            job?.Dispose();
            process.Dispose();
        }
    }
}
