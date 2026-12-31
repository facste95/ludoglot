import type { AI, Saved } from "./ai";
import type { Band, Position, Shortcut, ShortcutAction } from "./display";
import type { createCatalog } from "./models";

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
/** What the backend is doing, for a short notice over the game. */
export type Stage =
  | "loading"
  | "ready"
  | "reading"
  | "translating"
  | "done"
  | "empty"
  | "failed"
  | "refused"
  | "hidden"
  | "off";
export type Status = {
  saved?: boolean;
  diag?: Reading;
  googleUsage?: { characters: number; limit: number; blocked: boolean };
  canSnap?: boolean;
  blocks?: Block[];
  panels?: PanelBox[];
  suspended?: boolean;
  stage?: Stage;
  /** Why the translation service gets no requests for some minutes. */
  refusal?: string;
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
  offline?: boolean;
  glossary?: number;
  options?: Partial<
    Omit<AI, "translation" | "analysis"> & Record<"translation" | "analysis", Saved>
  >;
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
type Backend = {
  available(): Promise<boolean>;
  start(id: number, offline: boolean, config: Settings & { unsaved?: boolean }): Promise<Status>;
  stop(): Promise<void>;
  suspend(on: boolean): Promise<boolean>;
  sleep(): Promise<boolean>;
  heartbeat(id: number | null, hidden: boolean, snapshot: boolean): Promise<Status>;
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
  private state: Status = idle;
  private revision = 0;
  private pending: "start" | "heartbeat" | "suspend" | null = null;
  private hidden = true;
  private requested = false;
  private sleeping = false;
  private settled = 0;
  async suspend(on: boolean) {
    if (!this.state.active || this.pending === "start" || this.pending === "suspend") return;
    const token = ++this.revision;
    this.pending = "suspend";
    this.requested = false;
    this.publish({
      ...this.state,
      suspended: on,
      text: "",
      blocks: [],
      stage: undefined,
      canSnap: false,
    });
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
    this.requested = false;
    this.sleeping = this.hidden = true;
    this.publish({
      ...this.state,
      text: "",
      blocks: [],
      stage: undefined,
      canSnap: false,
      message: "Paused while the console sleeps",
    });
    try {
      await timed(this.backend.sleep());
    } catch (error) {
      report("sleep", error);
    }
  }
  /** Read one page as soon as the menu closes. */
  requestPage() {
    if (this.state.active && this.settings.manual && !this.state.suspended) this.requested = true;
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

  consent = false;
  setConsent = (allowed: boolean) => {
    if (this.consent === allowed) return;
    this.consent = allowed;
    this.settingsChanged();
  };
  private settingsRevision = 0;
  settingsSnapshot = () => this.settingsRevision;
  settingsChanged = () => {
    this.settingsRevision++;
    for (const listener of this.listeners) listener();
  };
  picks?: { game: number; source: string; target: string; terms: Record<string, string> };
  readonly drafts = new Map<number, Settings>();
  profileRevision = 0;
  catalog?: ReturnType<typeof createCatalog>;
  /** The games whose last change is not on the disk. */
  readonly unsaved = new Set<number>();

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
  private publish(value: Status) {
    // Most heartbeats repeat the same status. React redraws the overlay and the menu only for a
    // new object, while the listeners also follow what is not in it, such as an open menu.
    if (JSON.stringify(value) !== JSON.stringify(this.state)) this.state = value;
    for (const listener of this.listeners) listener();
  }
  stop(message = "") {
    const token = ++this.revision;
    this.pending = null;
    this.requested = false;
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
    this.requested = false;
    this.app = id;
    this.picks = undefined;
    this.hidden = true;
    const token = ++this.revision;
    this.pending = "start";
    this.publish({ active: true, message: "Starting…", text: "" });
    try {
      const request = this.unsaved.has(id) ? { ...config, unsaved: true } : config;
      const next = await timed(this.backend.start(id, offline, request));
      if (token !== this.revision) return;
      if (next.saved === true) this.unsaved.delete(id);
      this.publish({ ...next, text: "" });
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
    this.hidden = hidden;
    const { text, blocks, stage, canSnap } = this.state;
    if (hidden && (text || blocks?.length || stage || canSnap))
      this.publish({
        ...this.state,
        stage: undefined,
        text: "",
        blocks: [],
        ...(this.settings.manual ? { canSnap: false } : {}),
      });
    if (this.pending) return;
    this.pending = "heartbeat";
    const token = this.revision;
    try {
      const shot = !!(this.requested && !hidden && this.state.canSnap);
      if (shot) this.requested = false;
      const next = await timed(this.backend.heartbeat(id, hidden, shot));
      if (token === this.revision && next.suggestions && this.settings.glossary !== 0)
        this.picks = {
          game: this.settings.glossary ?? id,
          source: this.settings.source,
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
