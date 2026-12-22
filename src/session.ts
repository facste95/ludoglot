import type { AI } from "./ai";
import type { Band, Position } from "./display";

export type Status = {
  replace?: Band;
  active: boolean;
  message: string;
  text: string;
  layout?: string;
  regions?: Record<string, unknown>[];
  style?: Record<string, unknown>;
  suggestions?: Record<string, string>;
};
export type Settings = {
  ai?: AI;
  glossary?: number;
  options?: Partial<AI>;
  source: string;
  target: string;
  model: string;
  band: Band;
  position: Position;
  delay: number;
};
type Backend = {
  available(): Promise<boolean>;
  start(id: number, offline: boolean, config: Settings): Promise<Status>;
  stop(): Promise<void>;
  heartbeat(id: number | null, hidden: boolean): Promise<Status>;
};

const idle = { active: false, text: "", message: "" };
export const START_DELAY = 5;
const RPC_TIMEOUT_MS = 1500;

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
  console.warn("TranslateGame", operation, error instanceof Error ? error.name : typeof error);
}

export class Controller {
  private backend: Backend;
  private listeners = new Set<() => void>();
  private state: Status = idle;
  private revision = 0;
  private pending: "start" | "heartbeat" | null = null;
  private hidden = true;
  private app: number | null = null;
  settings: Settings = {
    source: "en",
    target: "it",
    model: "hy-mt3",
    band: "bottom",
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
  snapshot = () => this.state;
  subscribe = (fn: () => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };
  private publish(value: Status) {
    this.state = value;
    for (const listener of this.listeners) listener();
  }
  stop(message = "") {
    const token = ++this.revision;
    this.pending = null;
    this.app = null;
    this.publish({ ...idle, message });
    void timed(this.backend.stop()).catch((error) => {
      report("stop", error);
      if (token === this.revision && !message)
        this.publish({ ...idle, message: "Verifica l’arresto del plugin" });
    });
  }
  async start(id: number, offline: boolean, config: Settings) {
    if (this.state.active || !offline) return;
    this.settings = { ...config, ai: undefined };
    this.app = id;
    this.picks = undefined;
    this.hidden = true;
    const token = ++this.revision;
    this.pending = "start";
    this.publish({ active: true, message: "Avvio…", text: "" });
    try {
      const next = await timed(this.backend.start(id, offline, config));
      if (token === this.revision) this.publish({ ...next, text: "" });
    } catch (error) {
      report("start", error);
      if (token === this.revision) this.stop("Avvio non riuscito");
    } finally {
      if (token === this.revision) this.pending = null;
    }
  }
  async tick(id: number | null, hidden: boolean) {
    if (!this.state.active) return;
    if (id !== this.app) return this.stop("Gioco cambiato");
    // A menu opening supersedes even an in-flight reply. Tell the backend
    // immediately and do not let an older response undo the pause.
    if (hidden && !this.hidden && this.pending === "heartbeat") {
      ++this.revision;
      this.pending = null;
    }
    this.hidden = hidden;
    if (hidden && this.state.text) this.publish({ ...this.state, text: "" });
    if (this.pending) return;
    this.pending = "heartbeat";
    const token = this.revision;
    try {
      const next = await timed(this.backend.heartbeat(id, hidden));
      if (token === this.revision && next.suggestions && this.settings.glossary !== 0)
        this.picks = {
          game: this.settings.glossary ?? id!,
          target: this.settings.target,
          terms: next.suggestions,
        };
      if (token === this.revision)
        this.publish({
          ...next,
          text: hidden || this.hidden || !next.active ? "" : next.text,
        });
    } catch (error) {
      report("heartbeat", error);
      if (token === this.revision) this.stop("Connessione al gioco interrotta");
    } finally {
      if (token === this.revision) this.pending = null;
    }
  }
}
