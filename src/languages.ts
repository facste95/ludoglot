import { useEffect, useState } from "react";

const display = new Intl.DisplayNames(["en"], { type: "language" });
export const languageName = (code: string) => display.of(code) || code;

export const languageOptions = (languages: Record<string, string>) =>
  Object.keys(languages).map((data) => ({ data, label: languageName(data) }));

/** The names that Steam gives to the languages of a game. */
const steamNames: Record<string, string> = {
  english: "en",
  japanese: "ja",
  schinese: "zh-Hans",
  tchinese: "zh-Hant",
  koreana: "ko",
  russian: "ru",
  ukrainian: "uk",
  french: "fr",
  german: "de",
  spanish: "es",
  latam: "es",
  portuguese: "pt",
  brazilian: "pt",
  italian: "it",
  dutch: "nl",
  polish: "pl",
  turkish: "tr",
};

/** The language that Steam downloaded for a game. Inside the game it can be another one. */
export function useSteamLanguage(id: number | null) {
  const [found, setFound] = useState<{ id: number; code?: string }>();
  useEffect(() => {
    if (!id) return;
    const listener = SteamClient.Apps?.RegisterForAppDetails?.(id, (details) => {
      const name: string | undefined = details?.selectedLanguage?.strShortName;
      const code = steamNames[name ?? ""];
      setFound((old) => (old?.id === id && old.code === code ? old : { id, code }));
    });
    return () => listener?.unregister?.();
  }, [id]);
  return found?.id === id ? found?.code : undefined;
}
