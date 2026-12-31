using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using Windows.Media.Ocr;

namespace Ludoglot;

/// <summary>
/// The settings and the session. So far only manual reading of a whole window, with Hy-MT3.
/// </summary>
public partial class MainWindow : Window
{
    private const string ModelId = "hy-mt3";
    private const string Ready = "Press Ctrl+Alt+R in the game to translate the window.";
    private const int ReadKey = 1, HideKey = 2, HotKeyMessage = 0x0312;
    private const uint ControlAlt = 0x4003;  // With the flag that ignores a key held down.
    private static readonly TimeSpan Poll = TimeSpan.FromMilliseconds(100);

    private readonly Overlay overlay = new();
    private readonly DispatcherTimer watch = new() { Interval = Poll };
    private OcrEngine? recognizer;  // Of the language of the game.
    private Engine? engine;
    private GameWindow? game;  // Of the session.
    private int reading;  // Changes when a reading must no longer show its result.
    private bool busy, installed, downloading, available, closed;
    private Native.Rect shown;

    public MainWindow()
    {
        InitializeComponent();
        watch.Tick += (_, _) =>
        {
            if (overlay.IsVisible && (game?.InFront() != true || !shown.Equals(game.Frame()))) Clear();
        };
        Loaded += async (_, _) => await Open();
        // Back from the settings of Windows, where the language may have been added.
        Activated += (_, _) => { if (available && recognizer is null && From.SelectedValue is not null) FindRecognizer(); };
        Closed += (_, _) =>
        {
            closed = true;
            reading++;
            watch.Stop();
            overlay.Close();
            engine?.Dispose();
        };
    }

    private async Task Open()
    {
        // Both Python and the server need the Visual C++ runtime.
        foreach (var library in new[] { "msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll" })
        {
            if (!NativeLibrary.TryLoad(library, out var handle))
            {
                Say("Install the Microsoft Visual C++ Redistributable (x64), then reopen Ludoglot.");
                return;
            }
            NativeLibrary.Free(handle);
        }
        var folder = AppContext.BaseDirectory;
        try
        {
            engine = new Engine(Path.Combine(folder, "python", "python.exe"),
                Path.Combine(folder, "bridge.py"), process => new Native.Job(process));
            engine.Failed += () => Dispatcher.InvokeAsync(Unavailable);
            await Catalog();
            if (closed) return;
            available = Choices.IsEnabled = true;
        }
        catch (Exception error) when (error is IOException or InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            Journal.Add(error);
            Unavailable();
            return;
        }
        List();
        FindRecognizer();
    }

    private void Unavailable()
    {
        if (closed) return;
        available = false;
        End();
        Start.IsEnabled = Choices.IsEnabled = false;
        Say("Engine unavailable. Extract the whole ZIP and reopen Ludoglot.");
    }

    // Settings

    private void List()
    {
        var chosen = Games.SelectedItem as GameWindow;
        Games.ItemsSource = GameWindow.All();
        Games.SelectedItem = Games.Items.OfType<GameWindow>().FirstOrDefault(found => found.Handle == chosen?.Handle);
    }

    private async Task<bool> Catalog()
    {
        var reply = await engine!.Send("catalog");
        if (closed) return false;
        if (reply["ok"]?.GetValue<bool>() != true) throw new IOException("Catalog unavailable");
        if (From.ItemsSource is null)
        {
            From.ItemsSource = Names(reply["sources"]!).Where(name => name.Key != "uk").ToList();  // Windows cannot read it.
            To.ItemsSource = Names(reply["names"]!);
            From.SelectedValue = "en";
            To.SelectedValue = "it";
        }
        var model = reply["models"]!.AsArray().First(item => item!["id"]!.GetValue<string>() == ModelId)!;
        installed = model["installed"]!.GetValue<bool>();
        downloading = reply["busy"]!.GetValue<bool>();
        var size = model["size"]!.GetValue<long>() / 1e9;
        Model.Text = downloading ? $"{reply["message"]} {reply["progress"]!.GetValue<double>():P0}"
            : installed ? "Hy-MT3 1.8B is installed." : $"Hy-MT3 1.8B, {size:0.00} GB to download. {reply["message"]}";
        Install.Content = downloading ? "Cancel" : "Install";
        Install.Visibility = installed && !downloading ? Visibility.Collapsed : Visibility.Visible;
        Enable();
        return downloading;
    }

    private static List<KeyValuePair<string, string>> Names(JsonNode names) =>
        [.. names.AsObject().Select(name => KeyValuePair.Create(name.Key, $"{name.Value}")).OrderBy(name => name.Value)];

    private void FindRecognizer()
    {
        var before = recognizer;
        recognizer = ScreenText.For((string)From.SelectedValue);
        var name = ((KeyValuePair<string, string>)From.SelectedItem).Value;
        if (recognizer is null)
            Say($"Windows cannot read {name} text yet. Add {name} in Settings, Time & language, "
                + "Language & region, then reopen Ludoglot.");
        else if (before is null) Say("");
        Enable();
    }

    /// <summary>The two languages are never the same: choosing one twice swaps them.</summary>
    private void LanguageChanged(object sender, SelectionChangedEventArgs e)
    {
        if (From.SelectedValue is null || To.SelectedValue is null) return;
        if (Equals(From.SelectedValue, To.SelectedValue)
            && e.RemovedItems.OfType<KeyValuePair<string, string>>().FirstOrDefault() is { Key: not null } before)
        {
            var other = sender == From ? To : From;
            if (!other.Items.Contains(before))
            {
                ((ComboBox)sender).SelectedItem = before;
                Say($"Windows cannot read {before.Value} in a game.");
                return;
            }
            other.SelectedItem = before;
        }
        if (sender == From) FindRecognizer();
    }

    private void Enable() => Start.IsEnabled = available && (game is not null
        || (Choices.IsEnabled && installed && !downloading && recognizer is not null
            && Allowed.IsChecked == true && Games.SelectedItem is GameWindow));

    private void Say(string message)
    {
        if (Status.Text == message) return;
        Status.Text = message;
        Journal.Add(message);
    }

    private void RefreshClicked(object sender, RoutedEventArgs e) => List();
    private void AllowedChanged(object sender, RoutedEventArgs e) => Enable();

    /// <summary>The consent is for one window, so another choice asks for it again.</summary>
    private void GameChanged(object sender, SelectionChangedEventArgs e)
    {
        Allowed.IsChecked = false;
        Enable();
    }

    private async void InstallClicked(object sender, RoutedEventArgs e) => await Safely(async () =>
    {
        if (!available || engine is null) return;
        if (downloading)
        {
            await engine.Send("cancel");
            return;
        }
        Install.IsEnabled = false;
        try
        {
            await engine.Send("install", new() { ["model"] = ModelId });
            while (available && !closed && await Catalog())
            {
                Install.IsEnabled = true;
                await Task.Delay(300);
            }
        }
        finally { Install.IsEnabled = true; }
    });

    // Session

    private async void StartClicked(object sender, RoutedEventArgs e) => await Safely(async () =>
    {
        if (!available || engine is null) return;
        if (game is not null)
        {
            End();
            await engine.Send("stop");
            if (available && game is null) Say("Stopped.");
            return;
        }
        var chosen = (GameWindow)Games.SelectedItem;
        if (!chosen.Exists())
        {
            List();
            Say("The game closed. Choose an open window.");
            return;
        }
        Choices.IsEnabled = false;
        game = chosen;
        Start.Content = "Stop";
        Say("Loading the model…");
        var version = ++reading;
        var reply = await engine.Send("start", Request(chosen));
        reply = await Settled(reply, version, Rules.Loaded);
        if (version != reading) return;
        if (reply["ok"]?.GetValue<bool>() != true)
        {
            // Verification can mark an apparently installed model as damaged.
            Start.IsEnabled = false;
            await Catalog();
            if (version != reading) return;
            End();
            Say(installed ? $"{reply["message"]}" : "Click Install to download the model again.");
            return;
        }
        // Until loading ends, neither shortcut may cancel the startup poll.
        Journal.Add($"Start: {chosen.Program}, {chosen.Frame()}, {From.SelectedValue} to {To.SelectedValue}, "
            + $"read by {recognizer?.RecognizerLanguage.LanguageTag}");
        var window = new WindowInteropHelper(this).Handle;
        HwndSource.FromHwnd(window).AddHook(Pressed);
        var free = Native.RegisterHotKey(window, ReadKey, ControlAlt, 'R')
            & Native.RegisterHotKey(window, HideKey, ControlAlt, 'X');
        watch.Start();
        Say(free ? Ready : "Another program uses Ctrl+Alt+R or Ctrl+Alt+X.");
    });

    private JsonObject Request(GameWindow chosen) => new()
    {
        ["profile"] = Rules.Profile(chosen.Program),
        ["offline"] = true,
        ["source"] = (string)From.SelectedValue,
        ["target"] = (string)To.SelectedValue,
        ["model"] = ModelId,
        ["ai"] = new JsonObject
        {
            ["translation"] = new JsonObject { ["provider"] = "local", ["model"] = ModelId },
            ["analysis"] = new JsonObject { ["provider"] = "off", ["model"] = "" },
            ["consent"] = false,  // Only needed to send text to a service.
            ["display"] = "replace",  // The whole page at once, in place of the original.
        },
    };

    private void End()
    {
        reading++;
        watch.Stop();
        overlay.Hide();
        if (game is null) return;
        game = null;
        var window = new WindowInteropHelper(this).Handle;
        HwndSource.FromHwnd(window)?.RemoveHook(Pressed);
        Native.UnregisterHotKey(window, ReadKey);
        Native.UnregisterHotKey(window, HideKey);
        Choices.IsEnabled = true;
        Start.Content = "Start";
        Enable();
    }

    /// <summary>The game moved behind another window, or the user hid the page.</summary>
    private async void Clear()
    {
        reading++;
        overlay.Hide();
        Say(Ready);
        await Safely(async () => await engine!.Send("pause"));
    }

    private nint Pressed(nint window, int message, nint key, nint data, ref bool handled)
    {
        if (message != HotKeyMessage || game is null || closed) return 0;
        handled = true;
        if (key == HideKey) Clear();
        else if (key == ReadKey && !busy) _ = Safely(Read);
        return 0;
    }

    private async Task Read()
    {
        if (game is not { } chosen) return;
        if (!chosen.Exists())
        {
            End();
            await engine!.Send("stop");
            if (game is not null || closed) return;
            List();
            Say("The game closed. Choose an open window.");
            return;
        }
        if (!chosen.InFront() || chosen.Frame() is not { } frame)
        {
            Say("Paused. Bring the chosen window to the front.");
            return;
        }
        busy = true;
        var version = ++reading;
        try
        {
            Say("Reading…");
            JsonArray lines;
            using (var picture = await Capture.Window(chosen.Handle))
            {
                Journal.Add($"Picture of {picture.PixelWidth} x {picture.PixelHeight}");
                lines = await ScreenText.Read(recognizer!, picture);
            }
            Journal.Add($"Rows: {lines.Count}");
            if (version != reading) return;
            if (lines.Count == 0)
            {
                overlay.Hide();
                Say("No text found. Press Ctrl+Alt+R to try again.");
                return;
            }
            Say("Translating…");
            var again = overlay.IsVisible;
            var reply = await engine!.Send("feed", new()
            {
                ["blocks"] = lines, ["area"] = new JsonArray(0, 0, 1, 1), ["snapshot"] = true, ["again"] = again,
            });
            if (version != reading) return;
            if (reply["unchanged"]?.GetValue<bool>() == true)
            {
                Clear();
                return;
            }
            reply = await Settled(reply, version, Rules.Whole);
            if (version != reading) return;
            var message = $"{reply["message"]}";
            if (reply["ok"]?.GetValue<bool>() != true) End();
            else if (!chosen.InFront() || !frame.Equals(chosen.Frame()))
            {
                Clear();
                Say("The window changed. Bring it to the front and press Ctrl+Alt+R again.");
                return;
            }
            else if (reply["blocks"] is JsonArray { Count: > 0 } blocks)
            {
                shown = frame;
                overlay.Show((JsonArray)blocks.DeepClone(), frame);
                Journal.Add($"Shown: {blocks.Count}");
            }
            Say(message.Length > 0 ? message : "Press Ctrl+Alt+R again to hide this, or to translate new text.");
        }
        finally
        {
            busy = false;
        }
    }

    private async Task<JsonObject> Settled(JsonObject reply, int version, Func<JsonObject, bool> done)
    {
        try
        {
            return await Engine.PollUntil(reply, done, () => version == reading,
                () => engine!.Send("status"), Poll, TimeSpan.FromSeconds(90));
        }
        catch (TimeoutException)
        {
            if (version == reading)
            {
                End();
                Say("The model took too long. Start again.");
                try { await engine!.Send("stop").WaitAsync(TimeSpan.FromSeconds(5)); }
                catch (TimeoutException) { Unavailable(); }
            }
            return reply;
        }
    }

    /// <summary>Text of the game never ends up in a message or in a log.</summary>
    private async Task Safely(Func<Task> action)
    {
        try
        {
            await action();
        }
        catch (IOException error)
        {
            Journal.Add(error);
            Unavailable();
        }
        catch (TimeoutException error)
        {
            Journal.Add(error);
            Say("The window gave no picture. Use windowed or borderless mode in the game.");
        }
        catch (Exception error) when (error is InvalidOperationException
            or COMException or ArgumentException or UnauthorizedAccessException)
        {
            Journal.Add(error);
            Say("Could not read the window. Check that the game is open, then try again.");
        }
    }
}
