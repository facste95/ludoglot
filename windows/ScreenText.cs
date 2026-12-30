using System.Runtime.InteropServices.WindowsRuntime;
using System.Text.Json.Nodes;
using Windows.Globalization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;

namespace Ludoglot;

/// <summary>The recognizer that comes with Windows. It works on the computer, without a network.</summary>
internal static class ScreenText
{
    /// <summary>Nothing without the English recognizer, an optional part of Windows.</summary>
    internal static OcrEngine? English() =>
        OcrEngine.AvailableRecognizerLanguages
            .Where(language => language.LanguageTag.StartsWith("en", StringComparison.OrdinalIgnoreCase))
            .Select(OcrEngine.TryCreateFromLanguage)
            .FirstOrDefault(engine => engine is not null);

    /// <summary>The rows of a picture as the core expects them: places from 0 to 1, and colours.</summary>
    internal static async Task<JsonArray> Read(OcrEngine engine, SoftwareBitmap picture)
    {
        if (Math.Max(picture.PixelWidth, picture.PixelHeight) > OcrEngine.MaxImageDimension)
            throw new InvalidOperationException("The window is too large to read");
        var found = await engine.RecognizeAsync(picture);
        var data = new byte[4 * picture.PixelWidth * picture.PixelHeight];
        picture.CopyToBuffer(data.AsBuffer());
        var pixels = new Pixels(data, picture.PixelWidth, picture.PixelHeight);
        var rows = found.Lines.SelectMany(line => Pixels.Rows(line.Words.Select(word => new Word(
            word.Text, new(word.BoundingRect.X, word.BoundingRect.Y, word.BoundingRect.Width, word.BoundingRect.Height)))));
        return new JsonArray([.. rows.Select(row => Line(row, pixels))]);
    }

    private static JsonObject Line(Word row, Pixels pixels)
    {
        var (x, y, width, height) = row.Box;
        var background = pixels.Background(row.Box);
        var line = new JsonObject
        {
            ["text"] = row.Text,
            ["box"] = new JsonArray(
                x / pixels.Width, y / pixels.Height, width / pixels.Width, height / pixels.Height),
            ["background"] = Pixels.Hex(background),
        };
        if (pixels.Ink(row.Box, background) is { } ink) line["ink"] = Pixels.Hex(ink);
        return line;
    }
}
