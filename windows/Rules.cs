using System.Text.RegularExpressions;

namespace Ludoglot;

/// <summary>What a window is called decides whether it can be read, and which profile it has.</summary>
public static partial class Rules
{
    [GeneratedRegex(@"\bpoe[\s_-]*2(?!\d)", RegexOptions.IgnoreCase)]
    private static partial Regex ShortName();

    /// <summary>Path of Exile 2 is online only, so it is never read.</summary>
    public static bool Blocked(string program, string title)
    {
        var name = string.Concat($"{program}{title}".ToLowerInvariant().Where(char.IsLetterOrDigit));
        return name.Contains("pathofexile2") || (title.Length == 0 && name.Contains("pathofexile"))
            || ShortName().IsMatch($"{program} {title}");
    }

    /// <summary>The file name of the game, which stays the same when its title changes.</summary>
    public static string Profile(string program) => $"exe:{program.ToLowerInvariant()}";

    /// <summary>Whether a language of Windows, such as "zh-Hans-CN", is the one of the core, "zh-Hans".</summary>
    public static bool Speaks(string tag, string code) =>
        tag.Equals(code, StringComparison.OrdinalIgnoreCase)
            || tag.StartsWith(code + "-", StringComparison.OrdinalIgnoreCase);
}
