export type Choice = {
  provider: string;
  model: string;
  effort?: string;
  token: string;
  base: string;
};
/** What a profile remembers of a service: never its key. */
export type Saved = Pick<Choice, "provider" | "model" | "effort">;
export type AI = {
  linked?: boolean;
  googleLimit?: number;
  translation: Choice;
  analysis: Choice;
  story?: string[];
  baseStyle?: {
    color?: string;
    background?: string;
    opacity?: number;
    font?: string;
    size?: number;
    scale?: number;
  };
  display?: string;
  timing?: Record<string, number[]>;
  consent: boolean;
};
export const providers: Record<string, string> = {
  local: "On this Deck",
  joint: "Combine with translation",
  codex: "Codex CLI · OpenAI",
  "claude-code": "Claude Code CLI · Anthropic",
  google: "Google Translate · Cloud API",
  "google-free": "Google Translate (free, unofficial)",
  gemini: "Google Gemini",
  claude: "Anthropic Claude",
  openai: "OpenAI",
  compatible: "OpenAI-compatible",
  off: "Off",
};
export const UNOFFICIAL = "This service is unofficial and may stop at any time.";
/** Services that only translate: they read no notes and have no model to choose. */
export const isGoogle = (provider: string) => provider === "google" || provider === "google-free";
export function choice(provider: string, model = ""): Choice {
  return { provider, model, token: "", base: "" };
}
export function localModel(ai: AI) {
  const local = ai.translation.provider === "local" ? ai.translation.model : "";
  if (ai.analysis.provider !== "local") return local || "ocr-only";
  if (ai.analysis.model === "hy-mt3") throw Error("Hy-MT3 only translates.");
  return local || ai.analysis.model;
}

export function needsConsent(ai: AI) {
  return (
    ai.translation.provider !== "local" || !["local", "off", "joint"].includes(ai.analysis.provider)
  );
}
export function connectionOk(c: Choice) {
  if (["codex", "claude-code"].includes(c.provider)) return !c.token && !c.base;
  if (c.provider === "google-free") return c.model === "nmt" && !c.token && !c.base && !c.effort;
  if (c.provider === "google") return c.model === "nmt" && !!c.token.trim() && !c.base && !c.effort;
  if (c.provider !== "compatible")
    return ["gemini", "claude", "openai"].includes(c.provider) && !!c.token.trim() && !c.base;
  try {
    if (/[?#@\\]/u.test(c.base)) return false;
    if (!/^https?:\/\/[^/]+(?:\/[a-zA-Z0-9_-][\w.-]*)*\/v1$/u.test(c.base)) return false;
    if (!/^[!-~]+$/u.test(c.base)) return false;
    const url = new URL(c.base);
    if (/^\d+\./u.test(url.hostname) && c.base.split("/")[2].split(":")[0] !== url.hostname)
      return false;
    const host = url.hostname;
    if (
      url.username ||
      url.password ||
      url.search ||
      url.hash ||
      !url.pathname.endsWith("/v1") ||
      host.startsWith("169.254.") ||
      /^\[(?:fe[89ab]|::ffff:|::a9fe:|64:ff9b::a9fe:|fd00:ec2::254\])/iu.test(host)
    )
      return false;
    const lan = /^(?:127|10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.[\d.]+$/u.test(host);
    return (
      url.protocol === "https:" ||
      (url.protocol === "http:" &&
        !c.token &&
        (host === "localhost" || host === "[::1]" || /^\[f[cd][0-9a-f]{2}:/iu.test(host) || lan))
    );
  } catch {
    return false;
  }
}
function valid(c: Choice) {
  return (
    !!c.model.trim() &&
    (c.provider === "local" ? Object.keys(localNames).includes(c.model) : connectionOk(c))
  );
}
export function canSend(ai: AI) {
  try {
    localModel(ai);
  } catch {
    return false;
  }
  return (
    valid(ai.translation) &&
    !isGoogle(ai.analysis.provider) &&
    (!isGoogle(ai.translation.provider) || (!ai.linked && ai.analysis.provider !== "joint")) &&
    (ai.analysis.provider === "joint"
      ? ai.translation.provider !== "local" || ai.translation.model !== "hy-mt3"
      : ai.analysis.provider === "off" || valid(ai.analysis)) &&
    (!needsConsent(ai) || ai.consent === true)
  );
}
export function recipient(c: Choice): string {
  return c.provider === "compatible" ? c.base : providers[c.provider];
}

export const localNames = {
  "hy-mt3": "Hy-MT3 1.8B",
  qwen3: "Qwen3 0.6B",
  "qwen3-1.7b": "Qwen3 1.7B",
  "qwen3-4b": "Qwen3 4B",
  "gemma4-e2b": "Gemma 4 E2B · experimental",
};
export const BALANCED = 500;
const ECO = 1000;
export const PRESETS = [
  { data: 250, label: "Fast" },
  { data: BALANCED, label: "Balanced" },
  { data: ECO, label: "Power saver" },
];
export function pace(ocr: number, local: boolean) {
  return {
    ocr: [ocr, 8],
    translation: [ocr === ECO ? 1500 : local ? 0 : 1000, local ? 30 : 90],
    analysis: [ocr === ECO ? 15000 : 3000, 60],
  };
}
export function changeProvider(timing: Record<string, number[]>, fromRemote: boolean) {
  const speed = timing.ocr[0];
  // Recognise the pre-Ludoglot defaults but preserve manually edited pairs.
  const legacy = fromRemote ? [1000, 60] : [0, 25];
  if (
    ![legacy, pace(speed, !fromRemote).translation].some((pair) =>
      pair.every((n, i) => timing.translation[i] === n),
    )
  )
    return timing;
  return { ...timing, translation: pace(speed, fromRemote).translation };
}
