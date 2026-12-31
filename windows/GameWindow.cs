using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

namespace Ludoglot;

public sealed record GameWindow(nint Handle, uint Process, string Program, string Title)
{
    private const int ExtendedFrameBounds = 9;
    private const int Cloaked = 14;

    public override string ToString() => Title.Length == 0 ? Program : $"{Title} · {Program}";

    /// <summary>The place of the window in pixels of the screen, without its invisible borders.</summary>
    internal Native.Rect? Frame()
    {
        var found = Native.DwmGetWindowAttribute(Handle, ExtendedFrameBounds, out Native.Rect frame,
            Marshal.SizeOf<Native.Rect>()) == 0;
        return found && frame.Width > 0 && frame.Height > 0 ? frame : null;
    }

    internal bool Exists() => Owner(Handle) == Process;

    /// <summary>Whether this is still the same window, in front of the others.</summary>
    public bool InFront() =>
        Native.GetForegroundWindow() == Handle && !Native.IsIconic(Handle) && Exists();

    private static uint Owner(nint window)
    {
        _ = Native.GetWindowThreadProcessId(window, out var process);
        return process;
    }

    public static List<GameWindow> All()
    {
        List<GameWindow> windows = [];
        Native.EnumWindows((window, _) =>
        {
            if (Read(window) is { } found) windows.Add(found);
            return true;
        }, 0);
        return [.. windows.OrderBy(window => window.ToString(), StringComparer.OrdinalIgnoreCase)];
    }

    private static GameWindow? Read(nint window)
    {
        if (!Native.IsWindowVisible(window)) return null;
        // Windows keeps the apps of other desktops, and suspended ones, "visible" but cloaked.
        if (Native.DwmGetWindowAttribute(window, Cloaked, out int cloaked, sizeof(int)) == 0 && cloaked != 0)
            return null;
        var process = Owner(window);
        if (process == Environment.ProcessId) return null;
        var text = new StringBuilder(512);
        _ = Native.GetWindowText(window, text, text.Capacity);
        string program;
        try
        {
            using var owner = System.Diagnostics.Process.GetProcessById((int)process);
            program = owner.ProcessName;
        }
        catch (Exception error) when (error is ArgumentException or InvalidOperationException)
        {
            return null;  // It has just been closed.
        }
        var found = new GameWindow(window, process, program, text.ToString().Trim());
        var frame = found.Frame();
        // A game can be minimized now, so only the windows with a title may have no size.
        if (found.Title.Length == 0 || (frame is { } size && !Native.IsIconic(window)
            && (size.Width <= 220 || size.Height <= 110)))
            return null;
        return Rules.Blocked(program, found.Title) ? null : found;
    }
}
