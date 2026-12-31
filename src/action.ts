type State = {
  active: boolean;
  message: string;
  blocked: string;
  progress?: number;
  download?: { name: string; needed: number; free: number; small?: Small };
  failure: string;
  setup: string;
  game: boolean;
  consent: boolean;
  offline: boolean;
};

type Action = {
  kind: "stop" | "cancel" | "download" | "model" | "start";
  label: string;
  description: string;
  disabled: boolean;
};

export const size = (n: number) =>
  n < 1e9 ? `${Math.ceil(n / 1e6)} MB` : `${(n / 1e9).toFixed(1)} GB`;
export function space(needed: number, free: number) {
  return needed > free
    ? `Not enough space · ${size(needed)} needed, ${size(free)} free`
    : `${size(needed)} needed · ${size(free)} free`;
}
/** The model is there, and only what reads a language or what runs the model is missing. */
export type Lacks = "reader" | "engine";
type Small = { label: string; description: string; state: string };
export function small(item: { lacks?: Lacks } | undefined, language: string): Small | undefined {
  if (item?.lacks === "engine")
    return {
      label: "Update the engine",
      description: "Your model stays.",
      state: "Needs an update",
    };
  if (item?.lacks === "reader")
    return {
      label: `Download ${language}`,
      description: `What reads ${language} on the screen.`,
      state: `Needs ${language}`,
    };
  return undefined;
}
export const cancelLabel = (progress: number) => `Cancel · ${Math.floor(progress * 100)}%`;

export function nextAction(state: State): Action {
  const { active, message, blocked, progress, download, failure, setup } = state;
  if (active)
    return { kind: "stop", label: "Stop", description: message || "Translating", disabled: false };
  if (progress !== undefined)
    return {
      kind: "cancel",
      label: cancelLabel(progress),
      description: failure || message,
      disabled: false,
    };
  if (blocked) return { kind: "start", label: "Start", description: blocked, disabled: true };
  if (download) {
    const { name, needed, free, small } = download;
    return {
      kind: "download",
      label: failure ? `Try again · ${name}` : (small?.label ?? `Download ${name}`),
      description: [failure, small?.description, space(needed, free)].filter(Boolean).join(" "),
      disabled: needed > free,
    };
  }
  if (setup) return { kind: "model", label: "Go to Model", description: setup, disabled: false };
  const description = !state.game
    ? "Open an offline game."
    : !state.consent
      ? "Allow text sharing."
      : !state.offline
        ? "Confirm offline play."
        : "";
  return { kind: "start", label: "Start", description, disabled: !!description };
}
