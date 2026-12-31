using System.IO;
using System.Runtime.InteropServices;

namespace Ludoglot;

/// <summary>What the app did, with the time of each step, to understand a problem on another computer.</summary>
/// <remarks>It stays on the computer and never has the text of the game or the title of a window.</remarks>
internal static class Journal
{
    private static readonly object Turn = new();
    private static string? file;

    /// <summary>Start a new file. The one of the last time stays beside it, as after a crash.</summary>
    public static void Open(string folder)
    {
        try
        {
            Directory.CreateDirectory(folder);
            var path = Path.Combine(folder, "journal.txt");
            if (File.Exists(path)) File.Move(path, Path.Combine(folder, "journal-before.txt"), true);
            file = path;
            Add($"Ludoglot {typeof(Journal).Assembly.GetName().Version?.ToString(3)}, "
                + $"{RuntimeInformation.OSDescription}, {RuntimeInformation.OSArchitecture}");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            file = null;  // Ludoglot works without it.
        }
    }

    public static void Add(string step)
    {
        if (file is null) return;
        try
        {
            lock (Turn) File.AppendAllText(file, $"{DateTime.Now:HH:mm:ss.fff}  {step}{Environment.NewLine}");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            // A full disk must not stop a game.
        }
    }

    /// <summary>The kind of an error and where it was. Its message can quote a path or a text.</summary>
    public static void Add(Exception error)
    {
        var places = (error.StackTrace ?? "").Split('\n')
            .Select(line => line.Trim().Split(" in ")[0]).Where(line => line.Length > 0).Take(8);
        Add($"{error.GetType().Name} 0x{error.HResult:X8} {string.Join(" < ", places)}");
        if (error.InnerException is { } inner) Add(inner);
    }
}
