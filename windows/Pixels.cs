namespace Ludoglot;

/// <summary>A place on an image, in pixels.</summary>
public readonly record struct Box(double X, double Y, double Width, double Height)
{
    public double Right => X + Width;
    public double Bottom => Y + Height;

    public Box Union(Box other)
    {
        double x = Math.Min(X, other.X), y = Math.Min(Y, other.Y);
        return new(x, y, Math.Max(Right, other.Right) - x, Math.Max(Bottom, other.Bottom) - y);
    }

    public Box Grow(double across, double down) =>
        new(X - across, Y - down, Width + 2 * across, Height + 2 * down);
}

public readonly record struct Word(string Text, Box Box);

/// <summary>A captured window as blue, green, red and alpha bytes. It never leaves the memory.</summary>
public sealed record Pixels(byte[] Data, int Width, int Height)
{
    // Two columns of a menu are farther apart than two words of a sentence.
    private const double Gap = 1.6;

    /// <summary>Windows can read two labels of a row as one line. Splits it where the gap is wide.</summary>
    public static List<Word> Rows(IEnumerable<Word> words)
    {
        List<Word> rows = [];
        foreach (var word in words.Where(word => word.Text.Trim().Length > 0))
        {
            if (rows.Count > 0 && word.Box.X - rows[^1].Box.Right
                <= Gap * Math.Max(rows[^1].Box.Height, word.Box.Height))
                rows[^1] = new(Join(rows[^1].Text, word.Text), rows[^1].Box.Union(word.Box));
            else
                rows.Add(word);
        }
        return rows;
    }

    /// <summary>Windows gives each Chinese or Japanese character as a word, but they have no spaces.</summary>
    private static string Join(string before, string after) =>
        IsDense(before[^1]) || IsDense(after[0]) ? before + after : $"{before} {after}";

    private static bool IsDense(char c) =>
        c is >= '\u3000' and <= '\u30ff' or >= '\u3400' and <= '\u9fff'
            or >= '\uf900' and <= '\ufaff' or >= '\uff00' and <= '\uffef';

    private (int R, int G, int B) At(double x, double y)
    {
        var at = 4 * (Math.Clamp((int)y, 0, Height - 1) * Width + Math.Clamp((int)x, 0, Width - 1));
        return (Data[at + 2], Data[at + 1], Data[at]);
    }

    private static List<(int R, int G, int B)> Samples(
        Func<double, double, (int, int, int)> at, Box row, double across, double down)
    {
        List<(int, int, int)> found = [];
        for (var y = row.Y; y < row.Bottom; y += Math.Max(1, row.Height / down))
            for (var x = row.X; x < row.Right; x += Math.Max(1, row.Width / across))
                found.Add(at(x, y));
        return found;
    }

    private static (int R, int G, int B) Middle(IReadOnlyCollection<(int R, int G, int B)> colors)
    {
        int Median(Func<(int R, int G, int B), int> channel) =>
            colors.Select(channel).Order().ElementAt(colors.Count / 2);
        return (Median(c => c.R), Median(c => c.G), Median(c => c.B));
    }

    /// <summary>The most common colour of a row and of the space around it.</summary>
    public (int R, int G, int B) Background(Box row) =>
        Middle(Samples(At, row.Grow(4, 3), 60, 11)
            .GroupBy(c => (c.R / 32, c.G / 32, c.B / 32))
            .MaxBy(group => group.Count())!.ToList());

    /// <summary>
    /// The colour of the letters: the samples furthest in brightness from the background. The start
    /// of a row is left out, because a name or a number often has its own colour.
    /// </summary>
    public (int R, int G, int B)? Ink(Box row, (int R, int G, int B) background)
    {
        static int Light((int R, int G, int B) c) => 299 * c.R + 587 * c.G + 114 * c.B;
        var part = new Box(row.X + row.Width * 0.4, row.Y + 1, row.Width * 0.6 - 1, row.Height - 2);
        if (part.Width <= 0 || part.Height <= 0) return null;
        var samples = Samples(At, part, 60, 9);
        if (samples.Count < 20) return null;
        var far = samples.OrderByDescending(c => Math.Abs(Light(c) - Light(background)));
        return Middle(far.Take(Math.Max(5, samples.Count / 20)).ToList());
    }

    public static string Hex((int R, int G, int B) c) => $"#{c.R:x2}{c.G:x2}{c.B:x2}";
}
