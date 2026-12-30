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
    private static readonly TimeSpan Longest = TimeSpan.FromSeconds(90);

    private readonly Overlay overlay = new();
    private readonly DispatcherTimer watch = new() { Interval = Poll };
    private readonly OcrEngine? recognizer = ScreenText.English();
    private Engine? engine;
    private GameWindow? game;  // Of the session.
    private int reading;  // Changes when a reading must no longer show its result.
    private bool busy, installed;

    public MainWindow()
    {
        InitializeComponent();
        watch.Tick += (_, _) => { if (overlay.IsVisible && game?.InFront() != true) Clear(); };
        Loaded += async (_, _) => await Open();
        Closed += (_, _) => { overlay.Close(); engine?.Dispose(); };
    }

    private async Task Open()
    {
        var folder = AppContext.BaseDirectory;
        try
        {
            engine = new Engine(Path.Combine(folder, "python", "python.exe"),
                Path.Combine(folder, "bridge.py"), process => new Native.Job(process));
            engine.Failed += () => Dispatcher.Invoke(() => { End(); Say("Engine unavailable. Reopen Ludoglot."); });
            await Catalog();
        }
        catch (Exception error) when (error is IOException or System.ComponentModel.Win32Exception)
        {
            Say("Engine unavailable. Extract the whole ZIP and reopen Ludoglot.");
            return;
        }
        List();
        // The engine is compiled with the Microsoft tools, and not every computer has their library.
        if (!NativeLibrary.TryLoad("msvcp140.dll", out _))
            Say("Install the Microsoft Visual C++ Redistributable (x64), then reopen Ludoglot.");
        else if (recognizer is null)
            Say("Windows cannot read English text yet. Add English (United States) in Settings, "
                + "Time & language, Language & region, then reopen Ludoglot.");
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
        if (Languages.ItemsSource is null)
        {
            Languages.ItemsSource = reply["targets"]!.AsArray().Select(code => code!.GetValue<string>())
                .ToDictionary(code => code, English);
            Languages.SelectedValue = "it";
        }
        var model = reply["models"]!.AsArray().First(item => item!["id"]!.GetValue<string>() == ModelId)!;
        installed = model["installed"]!.GetValue<bool>();
        var working = reply["busy"]!.GetValue<bool>();
        var size = model["size"]!.GetValue<long>() / 1e9;
        Model.Text = working ? $"{reply["message"]} {reply["progress"]!.GetValue<double>():P0}"
            : installed ? "Hy-MT3 1.8B is installed." : $"Hy-MT3 1.8B, {size:0.00} GB to download. {reply["message"]}";
        Install.Content = working ? "Cancel" : "Install";
        Install.Visibility = installed && !working ? Visibility.Collapsed : Visibility.Visible;
        Enable();
        return working;
    }

    private static string English(string code) => code switch
    {
        "it" => "Italian", "es" => "Spanish", "fr" => "French", "de" => "German", "pt" => "Portuguese",
        "nl" => "Dutch", "pl" => "Polish", "tr" => "Turkish", "ja" => "Japanese", "ko" => "Korean", _ => code,
    };

    private void Enable() => Start.IsEnabled = game is not null
        || (installed && recognizer is not null && Allowed.IsChecked == true && Games.SelectedItem is GameWindow);

    private void Say(string message) => Status.Text = message;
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
        var cancel = (string)Install.Content == "Cancel";
        if (cancel) await engine!.Send("cancel");
        else await engine!.Send("install", new() { ["model"] = ModelId });
        if (cancel) return;  // The loop of the installation is still running.
        while (await Catalog()) await Task.Delay(300);
    });

    // Session

    private async void StartClicked(object sender, RoutedEventArgs e) => await Safely(async () =>
    {
        if (game is not null)
        {
            End();
            await engine!.Send("stop");
            Say("Stopped.");
            return;
        }
        var chosen = (GameWindow)Games.SelectedItem;
        var reply = await engine!.Send("start", new()
        {
            ["profile"] = Rules.Profile(chosen.Program),
            ["offline"] = true,
            ["target"] = (string)Languages.SelectedValue,
            ["model"] = ModelId,
            ["ai"] = new JsonObject
            {
                ["translation"] = new JsonObject { ["provider"] = "local", ["model"] = ModelId },
                ["analysis"] = new JsonObject { ["provider"] = "off", ["model"] = "" },
                ["consent"] = false,  // Only needed to send text to a service.
                ["display"] = "replace",  // The whole page at once, in place of the original.
            },
        });
        if (reply["ok"]?.GetValue<bool>() != true)
        {
            Say($"{reply["message"]}");
            return;
        }
        game = chosen;
        Choices.IsEnabled = false;
        Start.Content = "Stop";
        var window = new WindowInteropHelper(this).Handle;
        HwndSource.FromHwnd(window).AddHook(Pressed);
        var free = Native.RegisterHotKey(window, ReadKey, ControlAlt, 'R')
            & Native.RegisterHotKey(window, HideKey, ControlAlt, 'X');
        watch.Start();
        Say("Loading the model…");
        reply = await Settled(reply, ++reading, answer => answer["loading"]?.GetValue<bool>() != true);
        if (game is null) return;
        if (reply["ok"]?.GetValue<bool>() != true) End();
        Say(game is null ? $"{reply["message"]}" : free ? Ready : "Another program uses Ctrl+Alt+R or Ctrl+Alt+X.");
    });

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
        if (message != HotKeyMessage) return 0;
        handled = true;
        if (key == HideKey) Clear();
        else if (key == ReadKey && !busy) _ = Safely(Read);
        return 0;
    }

    private async Task Read()
    {
        if (game is not { } chosen) return;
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
                lines = await ScreenText.Read(recognizer!, picture);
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
            if (reply["unchanged"]?.GetValue<bool>() == true)
            {
                Clear();
                return;
            }
            reply = await Settled(reply, version, Whole);
            if (version != reading) return;
            var message = $"{reply["message"]}";
            if (reply["ok"]?.GetValue<bool>() != true) End();
            else if (reply["blocks"] is JsonArray { Count: > 0 } blocks && chosen.InFront())
                overlay.Show((JsonArray)blocks.DeepClone(), frame);
            Say(message.Length > 0 ? message : "Press Ctrl+Alt+R again to hide this, or to translate new text.");
        }
        finally
        {
            busy = false;
        }
    }

    /// <summary>A page shows all at once, or as far as it got when a problem stops it.</summary>
    private static bool Whole(JsonObject reply) =>
        $"{reply["message"]}".Length > 0
        || (reply["diag"] is JsonObject diag
            && (diag["shown"]?.GetValue<int>() ?? 0) >= (diag["kept"]?.GetValue<int>() ?? 0));

    private async Task<JsonObject> Settled(JsonObject reply, int version, Func<JsonObject, bool> done)
    {
        var end = DateTime.UtcNow + Longest;
        while (version == reading && reply["ok"]?.GetValue<bool>() == true && !done(reply) && DateTime.UtcNow < end)
        {
            await Task.Delay(Poll);
            reply = await engine!.Send("status");
        }
        return reply;
    }

    /// <summary>Text of the game never ends up in a message or in a log.</summary>
    private async Task Safely(Func<Task> action)
    {
        try
        {
            await action();
        }
        catch (TimeoutException)
        {
            Say("The window gave no picture. Use windowed or borderless mode in the game.");
        }
        catch (Exception error) when (error is IOException or InvalidOperationException
            or COMException or ArgumentException)
        {
            Say("Could not read the window. Check that the game is open, then try again.");
        }
    }
}
