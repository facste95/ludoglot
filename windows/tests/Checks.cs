using System.Diagnostics;
using System.Text.Json.Nodes;
using Ludoglot;

// Usage: Checks <python> <folder with bridge.py and py_modules>. It starts the real core, without a model.
var failed = 0;

void Check(string name, bool good)
{
    Console.WriteLine($"{(good ? "ok  " : "FAIL")} {name}");
    if (!good) failed++;
}

var version = JsonNode.Parse(File.ReadAllText("package.json"))!["version"]!.GetValue<string>();
var built = FileVersionInfo.GetVersionInfo(Path.Combine(args[1], "Ludoglot.dll")).ProductVersion;
Check($"Windows app {built}, package.json {version}", built?.Split('+')[0] == version);

// Rules
foreach (var (program, title) in new[]
    { ("PathOfExile2", ""), ("Game", "Path of Exile 2"), ("PoE2", "x"), ("game", "poe 2"), ("PathOfExile_x64", "") })
    Check($"blocked: {program} {title}", Rules.Blocked(program, title));
foreach (var (program, title) in new[] { ("disco", "Disco Elysium"), ("PathOfExile", "Path of Exile"), ("poe", "Poe 21") })
    Check($"allowed: {program} {title}", !Rules.Blocked(program, title));

// Journal
var kept = Directory.CreateTempSubdirectory("ludoglot").FullName;
Journal.Open(kept);
try { throw new InvalidOperationException("private"); }
catch (InvalidOperationException error) { Journal.Add(error); }
Journal.Open(kept);
var before = File.ReadAllText(Path.Combine(kept, "journal-before.txt"));
Check("the journal names an error without its message",
    before.Contains("InvalidOperationException") && !before.Contains("private"));
Check("a new journal starts empty", File.ReadAllLines(Path.Combine(kept, "journal.txt")).Length == 1);
Directory.Delete(kept, true);

// Rows
Word At(string text, double x, double width) => new(text, new(x, 10, width, 20));
var rows = Pixels.Rows([At("New", 10, 40), At("Game", 58, 50), At("Options", 300, 70), At(" ", 372, 4)]);
Check("two columns are two rows", rows.Select(row => row.Text).SequenceEqual(["New Game", "Options"]));
var written = Pixels.Rows([At("开", 10, 20), At("始", 32, 20), At("20", 54, 20), At("새", 300, 20), At("게임", 326, 40)]);
Check("Chinese has no spaces and Korean has", written.Select(row => row.Text).SequenceEqual(["开始20", "새 게임"]));
foreach (var (tag, code, right) in new[]
    { ("en-US", "en", true), ("ja", "ja", true), ("zh-Hans-CN", "zh-Hans", true), ("zh-Hant-TW", "zh-Hans", false), ("de-DE", "en", false) })
    Check($"recognizer {tag} for {code}", Rules.Speaks(tag, code) == right);
Check("a row covers its words", rows[0].Box == new Box(10, 10, 98, 20));

// Colours: a dark panel with light strokes, at the edge of the picture.
const int width = 200, height = 40;
var data = new byte[4 * width * height];
for (var y = 0; y < height; y++)
    for (var x = 0; x < width; x++)
    {
        var stroke = x % 8 < 2 && y is > 10 and < 30;
        byte[] color = stroke ? [180, 220, 240, 255] : [40, 20, 10, 255];
        color.CopyTo(data, 4 * (y * width + x));
    }
var pixels = new Pixels(data, width, height);
var text = new Box(0, 10, width, 20);
var background = pixels.Background(text);
Check("background", Pixels.Hex(background) == "#0a1428");
Check("ink", pixels.Ink(text, background) is { } ink && Pixels.Hex(ink) == "#f0dcb4");
Check("a place too small has no ink", pixels.Ink(new Box(5, 5, 1, 1), background) is null);

// A first page after idle can have a message while the model wakes.
var waking = new JsonObject
{
    ["ok"] = true, ["waking"] = true, ["message"] = "Loading the model…",
    ["diag"] = new JsonObject { ["kept"] = 1, ["shown"] = 0 },
};
var pending = new JsonObject { ["ok"] = true, ["diag"] = new JsonObject { ["kept"] = 1, ["shown"] = 0 } };
var ready = new JsonObject { ["ok"] = true, ["diag"] = new JsonObject { ["kept"] = 1, ["shown"] = 1 } };
var answers = new Queue<JsonObject>([pending, ready]);
var page = await Engine.PollUntil(waking, Rules.Whole, () => true,
    () => Task.FromResult(answers.Dequeue()), TimeSpan.Zero, TimeSpan.FromSeconds(1));
Check("one reading waits for wake and translation", page == ready);
Check("a warning ends a partial page", Rules.Whole(new JsonObject { ["message"] = "Partial translation." }));
var timedOut = false;
try
{
    await Engine.PollUntil(waking, Rules.Whole, () => true,
        () => Task.FromResult(waking), TimeSpan.Zero, TimeSpan.Zero);
}
catch (TimeoutException) { timedOut = true; }
Check("a model that never wakes times out", timedOut);
var refusedLoad = new JsonObject { ["ok"] = false };
var startReply = new JsonObject { ["ok"] = true, ["loading"] = true };
var verified = await Engine.PollUntil(startReply, Rules.Loaded, () => true,
    () => Task.FromResult(refusedLoad), TimeSpan.Zero, TimeSpan.FromSeconds(1));
Check("verification failure reaches the window", verified == refusedLoad);
var canceled = await Engine.PollUntil(startReply, Rules.Loaded, () => false,
    () => throw new Exception("Stale session polled"), TimeSpan.Zero, TimeSpan.FromSeconds(1));
Check("stopping cancels a loading poll", canceled == startReply);

// Engine
var bridge = Path.Combine(args[1], "bridge.py");
Process? orphan = null;
try
{
    using var failedStart = new Engine(args[0], bridge, child =>
    {
        orphan = Process.GetProcessById(child.Id);
        throw new System.ComponentModel.Win32Exception(5);
    });
}
catch (System.ComponentModel.Win32Exception) when (orphan is not null) { }
Check("failed job assignment leaves no child", orphan?.WaitForExit(5000) == true);
orphan?.Dispose();

var ended = new TaskCompletionSource();
using (var engine = new Engine(args[0], bridge))
{
    engine.Failed += ended.SetResult;
    var replies = await Task.WhenAll(engine.Send("catalog"), engine.Send("status"), engine.Send("nonsense"));
    Check("each answer reaches its request", replies[0]["models"] is JsonArray { Count: > 0 }
        && replies[1]["active"]!.GetValue<bool>() == false && replies[2]["ok"]!.GetValue<bool>() == false);
    var refused = await engine.Send("start", new() { ["profile"] = "", ["offline"] = false, ["target"] = "it", ["model"] = "hy-mt3" });
    Check("both lists of languages have a name", $"{replies[0]["sources"]!["ja"]}" == "Japanese"
        && $"{replies[0]["names"]!["it"]}" == "Italian");
    Check("no session without the consent", refused["ok"]!.GetValue<bool>() == false);
}
Check("closing on purpose is not a failure", !ended.Task.IsCompleted);

using (var engine = new Engine(args[0], Path.Combine(args[1], "missing.py")))
{
    engine.Failed += () => ended.TrySetResult();
    var lost = false;
    try { await engine.Send("status").WaitAsync(TimeSpan.FromSeconds(10)); }
    catch (IOException) { lost = true; }
    Check("a request to an engine that ended fails at once", lost);
}

if (OperatingSystem.IsWindows())
{
    // As after a crash of the app: nobody asks the process to stop.
    using var process = Process.Start(new ProcessStartInfo(args[0], ["-c", "import time; time.sleep(60)"]))!;
    var job = new Native.Job(process);
    Check("the engine runs in the job", !process.WaitForExit(300));
    job.Dispose();
    Check("the engine ends with the app", process.WaitForExit(5000));
}

Console.WriteLine(failed == 0 ? "OK" : $"{failed} failed");
return failed == 0 ? 0 : 1;
