using System.Globalization;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;

namespace Ludoglot;

/// <summary>Draws each translation over its original. Every place is a part of the window, from 0 to 1.</summary>
internal sealed class Canvas : FrameworkElement
{
    private const double Smallest = 10;
    private static readonly Color Dark = Color.FromRgb(13, 18, 26);
    private JsonArray blocks = [];

    internal void Show(JsonArray value)
    {
        blocks = value;
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext drawing)
    {
        foreach (var block in blocks.OfType<JsonObject>()) Draw(drawing, block);
    }

    private void Draw(DrawingContext drawing, JsonObject block)
    {
        var text = block["text"]?.GetValue<string>();
        if (string.IsNullOrEmpty(text) || block["box"] is not JsonArray { Count: 4 } box) return;
        var place = new Rect(Number(box[0]) * ActualWidth, Number(box[1]) * ActualHeight,
            Number(box[2]) * ActualWidth, Number(box[3]) * ActualHeight);
        var rows = block["rows"]?.GetValue<int>() ?? 1;
        // A longer word takes the free space beside its label before its letters get smaller.
        if (rows == 1 && block["sides"] is JsonArray { Count: 2 } sides)
            place = new(place.X, place.Y, Math.Max(place.Width, Number(sides[1]) * ActualWidth - place.X), place.Height);
        var room = Math.Min(Math.Max(place.Height, Number(block["room"]) * ActualHeight), ActualHeight - place.Y);
        if (place.Width < 1 || room < 1) return;

        var style = block["style"] as JsonObject;
        var background = Parse(style?["background"], Dark);
        var ink = new SolidColorBrush(Parse(style?["color"], Colors.White));
        var line = Number(block["line"]) is var known and > 0 ? known * ActualHeight : place.Height / rows;
        var tall = line * 0.82;
        var letters = Number(block["em"]) * ActualWidth;
        var size = Math.Clamp(letters > 0 ? Math.Min(tall, Math.Max(letters, tall * 0.7)) : tall, Smallest, 60);

        var laid = Lay(text, size, place.Width, ink, style);
        while (laid.Height > room && size > Smallest)
        {
            size = Math.Max(Smallest, size * 0.94);
            laid = Lay(text, size, place.Width, ink, style);
        }
        laid.MaxTextHeight = Math.Max(room, laid.Height > room ? line : laid.Height);
        var width = Math.Max(Number(box[2]) * ActualWidth, laid.WidthIncludingTrailingWhitespace);
        var height = Math.Max(place.Height, laid.Height);
        drawing.DrawRectangle(new SolidColorBrush(background), null,
            new Rect(place.X - 2, place.Y - 1, Math.Min(width, place.Width) + 4, height + 2));
        // A paragraph starts where the original does. A single row stays centred on it.
        drawing.DrawText(laid, new Point(place.X, rows > 1 ? place.Y : place.Y + (height - laid.Height) / 2));
    }

    private FormattedText Lay(string text, double size, double width, Brush ink, JsonObject? style)
    {
        var family = style?["font"]?.GetValue<string>() switch
        {
            "serif" => "Georgia",
            "mono" => "Consolas",
            _ => "Segoe UI",
        };
        var face = new Typeface(new FontFamily(family), FontStyles.Normal, FontWeights.Medium, FontStretches.Normal);
        return new(text, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, face, size, ink,
            VisualTreeHelper.GetDpi(this).PixelsPerDip) { MaxTextWidth = width };
    }

    private static double Number(JsonNode? value) => value?.GetValue<double>() ?? 0;

    private static Color Parse(JsonNode? value, Color fallback) =>
        value?.GetValue<string>() is { Length: 7 } hex
        && uint.TryParse(hex.AsSpan(1), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out var n)
            ? Color.FromRgb((byte)(n >> 16), (byte)(n >> 8), (byte)n)
            : fallback;
}

/// <summary>A window over the game that takes neither clicks nor focus.</summary>
internal sealed class Overlay : Window
{
    private const int ExtendedStyle = -20;
    private const nint PassThrough = 0x20 | 0x80 | 0x08000000;  // Clicks, task bar and focus.
    private const nint AboveAll = -1;
    private const uint NoActivate = 0x10;
    private readonly Canvas canvas = new();

    internal Overlay()
    {
        AllowsTransparency = true;
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.NoResize;
        Background = Brushes.Transparent;
        ShowActivated = false;
        ShowInTaskbar = false;
        Topmost = true;
        IsHitTestVisible = false;
        Content = canvas;
        SourceInitialized += (_, _) => Native.SetWindowLongPtr(
            Handle, ExtendedStyle, Native.GetWindowLongPtr(Handle, ExtendedStyle) | PassThrough);
    }

    private nint Handle => new WindowInteropHelper(this).EnsureHandle();

    internal void Show(JsonArray blocks, Native.Rect frame)
    {
        canvas.Show(blocks);
        if (!IsVisible) Show();
        // In pixels of the screen, because two monitors can have different scales.
        Native.SetWindowPos(Handle, AboveAll, frame.Left, frame.Top, frame.Width, frame.Height, NoActivate);
    }
}
