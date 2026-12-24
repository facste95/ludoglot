import type { AI } from "./ai";
import type { Band, Position, Shortcut, ShortcutAction } from "./display";

export type PanelBox = {
  box: number[];
  room: number;
  style?: Record<string, unknown>;
  count: number;
};
export type Block = {
  panel?: number;
  /** The edges that a longer label can reach beside its original. */
  sides?: number[];
  text: string;
  box: number[];
  line?: number;
  rows?: number;
  /** The font size that makes the text as wide as the original, in widths of the screen. */
  em?: number;
  /** How far below its speaker or number a reply hangs, in widths of the screen. */
  indent?: number;
  room?: number;
  style?: Record<string, unknown>;
};
type Reading = {
  phase: "empty" | "filtered" | "stabilizing" | "translating" | "ready" | "retry" | "failed";
  raw: number;
  kept: number;
  shown: number;
};
export type Status = {
  diag?: Reading;
  googleUsage?: { characters: number; limit: number; blocked: boolean };
  canSnap?: boolean;
  blocks?: Block[];
  panels?: PanelBox[];
  suspended?: boolean;
  active: boolean;
  message: string;
  text: string;
  suggestions?: Record<string, string>;
};
// The menu pauses capture. Describe the last read separately from the current action.
export function lastReading({ phase, raw, kept, shown }: Reading) {
  if (![raw, kept, shown].every((n) => Number.isSafeInteger(n) && n >= 0)) return "";
  switch (phase) {
    case "empty":
      return "No text detected. Check the selected area.";
    case "filtered":
      return `${raw === 1 ? "1 line detected" : `${raw} lines detected`} · No translatable text.`;
    case "stabilizing":
      return "Text was still changing when reading paused.";
    case "translating":
      return "Reading paused while translating.";
    case "ready":
      return `Translated blocks · ${shown} of ${kept}`;
    case "retry":
      return "Reading paused before retry.";
    case "failed":
      return "Translation failed. Check the service and model.";
    default:
      return "";
  }
}

export type Settings = {
  ai?: AI;
  glossary?: number;
  options?: Partial<AI>;
  source: string;
  target: string;
  model: string;
  band: Band;
  area?: number[];
  manual?: boolean;
  onInput?: boolean;
  enhancedOCR?: boolean;
  shortcut?: Shortcut;
  pauseShortcut?: Shortcut;
  sessionShortcut?: Shortcut;
  /** Combinations of a keyboard, a mouse or a pad that Steam does not report. */
  deviceKeys?: Partial<Record<ShortcutAction, number[]>>;
  position: Position;
  delay: number;
};
// The guide belongs only to the local UI and must not enter the saved profile or RPC settings.
type ViewState = Status & { guide?: { game: number; box: number[] } };

type Backend = {
  available(): Promise<boolean>;
  start(id: number, offline: boolean, config: Settings): Promise<Status>;
  stop(): Promise<void>;
  suspend(on: boolean): Promise<boolean>;
  sleep(): Promise<boolean>;
  heartbeat(
    id: number | null,
    hidden: boolean,
    snapshot: boolean,
    pressed: boolean,
  ): Promise<Status>;
};

const idle = { active: false, text: "", message: "" };
export const START_DELAY = 5;
const RPC_TIMEOUT_MS = 1500;
// Steam and Decky can take a while to answer just after waking up.
const WAKE_MS = 15_000;

export async function timed<T>(request: Promise<T>, timeout = RPC_TIMEOUT_MS): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      request,
      new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new DOMException("Timeout", "TimeoutError")), timeout);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

// Never log exception messages: they may include text from the game.
export function report(operation: string, error: unknown) {
  console.warn("Ludoglot", operation, error instanceof Error ? error.name : typeof error);
}

export class Controller {
  private backend: Backend;
  private listeners = new Set<() => void>();
  private state: ViewState = idle;
  private revision = 0;
  private pending: "start" | "heartbeat" | "suspend" | null = null;
  private hidden = true;
  private request: "keys" | "panel" | null = null;
  private pressed = false;
  private sleeping = false;
  private settled = 0;
  get focused() {
    return this.state.active && !this.hidden && this.pending !== "start";
  }
  press() {
    if (
      !this.focused ||
      !this.settings.onInput ||
      this.state.suspended ||
      this.pending === "suspend"
    )
      return;
    if (this.pending === "heartbeat") {
      this.revision++;
      this.pending = null;
    }
    this.pressed = true;
    this.publish({ ...this.state, blocks: [], text: "" });
  }
  async suspend(on: boolean) {
    if (!this.state.active || this.pending === "start" || this.pending === "suspend") return;
    const token = ++this.revision;
    this.pending = "suspend";
    this.request = null;
    this.pressed = false;
    this.publish({ ...this.state, suspended: on, text: "", blocks: [], canSnap: false });
    try {
      if (!(await timed(this.backend.suspend(on))) && token === this.revision)
        this.stop("Could not change translation visibility");
    } catch (error) {
      report("suspend", error);
      if (token === this.revision) this.stop("Lost connection to the game");
    } finally {
      if (token === this.revision) this.pending = null;
    }
  }
  /** Nothing is sent while the console sleeps. The session goes on with the first tick after it. */
  async sleep() {
    if (!this.state.active || this.sleeping || this.pending === "start") return;
    ++this.revision;
    this.pending = null;
    this.request = null;
    this.pressed = false;
    this.sleeping = this.hidden = true;
    this.publish({
      ...this.state,
      text: "",
      blocks: [],
      canSnap: false,
      message: "Paused while the console sleeps",
    });
    try {
      await timed(this.backend.sleep());
    } catch (error) {
      report("sleep", error);
    }
  }
  requestPage(fromPanel = false) {
    if (!this.state.active || !this.settings.manual || this.state.suspended) return;
    if (fromPanel) this.request = "panel";
    else if (!this.hidden && this.state.canSnap) this.request = "keys";
  }
  private app: number | null = null;
  settings: Settings = {
    source: "en",
    target: "it",
    model: "hy-mt3",
    band: "whole",
    position: "top",
    delay: START_DELAY,
  };

  connections?: Omit<AI, "consent">;
  gameKey?: number;
  picks?: { game: number; target: string; terms: Record<string, string> };
  readonly drafts = new Map<number, Settings>();

  constructor(backend: Backend) {
    this.backend = backend;
  }
  async available() {
    try {
      return await timed(this.backend.available());
    } catch (error) {
      report("available", error);
      return false;
    }
  }
  owns(id: number) {
    return this.state.active && this.app === id;
  }
  snapshot = () => this.state;
  subscribe = (fn: () => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };
  preview(guide?: ViewState["guide"]) {
    if (this.state.active || (!guide && !this.state.guide)) return;
    this.publish({ ...this.state, guide });
  }
  private publish(value: ViewState) {
    // Most heartbeats repeat the same status. React redraws the overlay and the menu only for a
    // new object, while the listeners also follow what is not in it, such as an open menu.
    if (JSON.stringify(value) !== JSON.stringify(this.state)) this.state = value;
    for (const listener of this.listeners) listener();
  }
  stop(message = "") {
    const token = ++this.revision;
    this.pending = null;
    this.request = null;
    this.pressed = false;
    this.sleeping = false;
    this.settled = 0;
    this.app = null;
    this.publish({ ...idle, message });
    void timed(this.backend.stop()).catch((error) => {
      report("stop", error);
      if (token === this.revision && !message)
        this.publish({ ...this.state, message: "Check that the plugin stopped" });
    });
  }
  async start(id: number, offline: boolean, config: Settings) {
    if (this.state.active || !offline) return;
    this.settings = { ...config, ai: undefined };
    this.request = null;
    this.app = id;
    this.picks = undefined;
    this.hidden = true;
    const token = ++this.revision;
    this.pending = "start";
    this.publish({ active: true, message: "Starting…", text: "" });
    try {
      const next = await timed(this.backend.start(id, offline, config));
      if (token === this.revision) this.publish({ ...next, text: "" });
    } catch (error) {
      report("start", error);
      if (token === this.revision) this.stop("Could not start");
    } finally {
      if (token === this.revision) this.pending = null;
    }
  }
  async tick(id: number | null, hidden: boolean) {
    if (!this.state.active) return;
    if (this.sleeping) {
      this.sleeping = false;
      this.settled = performance.now() + WAKE_MS;
    }
    if (id === null || id !== this.app) return this.stop("Game changed");
    // A menu opening supersedes even an in-flight reply. Tell the backend
    // immediately and do not let an older response undo the pause.
    if (hidden && !this.hidden && this.pending === "heartbeat") {
      ++this.revision;
      this.pending = null;
    }
    if (hidden) this.pressed = false;
    if (hidden && this.request === "keys") this.request = null;
    this.hidden = hidden;
    if (hidden && (this.state.text || this.state.blocks?.length || this.state.canSnap))
      this.publish({
        ...this.state,
        text: "",
        blocks: [],
        ...(this.settings.manual ? { canSnap: false } : {}),
      });
    if (this.pending) return;
    this.pending = "heartbeat";
    const token = this.revision;
    try {
      const shot = !!(this.request && !hidden && this.state.canSnap);
      if (shot) this.request = null;
      const pressed = this.pressed;
      this.pressed = false;
      const next = await timed(this.backend.heartbeat(id, hidden, shot, pressed));
      if (token === this.revision && next.suggestions && this.settings.glossary !== 0)
        this.picks = {
          game: this.settings.glossary ?? id,
          target: this.settings.target,
          terms: next.suggestions,
        };
      if (token === this.revision)
        this.publish({
          ...next,
          ...(this.settings.manual && (hidden || this.hidden || next.suspended || !next.active)
            ? { canSnap: false }
            : {}),
          ...(next.blocks && (hidden || this.hidden || next.suspended || !next.active)
            ? { blocks: [] }
            : {}),
          text: hidden || this.hidden || next.suspended || !next.active ? "" : next.text,
        });
    } catch (error) {
      report("heartbeat", error);
      if (token === this.revision && performance.now() >= this.settled)
        this.stop("Lost connection to the game");
    } finally {
      if (token === this.revision) this.pending = null;
    }
  }
}
