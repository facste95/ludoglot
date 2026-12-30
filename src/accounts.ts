import type { Choice } from "./ai";
import { type Account, rpc } from "./rpc";

const SAVE_DELAY_MS = 800;
const services = ["openai", "claude", "gemini", "google", "compatible"];

/** The keys of the online services, shared by every game and by both roles. */
class Accounts {
  private known: Record<string, Account> = {};
  private waiting = new Map<string, ReturnType<typeof setTimeout>>();
  private loading?: Promise<void>;
  loaded = false;
  /** The services whose last change is not on the disk. */
  readonly unsaved = new Set<string>();

  load() {
    this.loading ??= rpc("accounts").then(
      (saved) => {
        // Something typed while the file was being read is newer.
        this.known = { ...saved, ...this.known };
        this.loaded = true;
      },
      () => {
        this.loading = undefined;
      },
    );
    return this.loading;
  }
  fill(value: Choice): Choice {
    if (!services.includes(value.provider)) return value;
    return { ...value, ...(this.known[value.provider] ?? { token: "", base: "" }) };
  }
  /** Saves at the end of the typing. */
  set({ provider, token, base }: Choice, done: () => void) {
    const old = this.known[provider] ?? { token: "", base: "" };
    if (!services.includes(provider) || (old.token === token && old.base === base)) return;
    this.known[provider] = { token, base };
    clearTimeout(this.waiting.get(provider));
    this.waiting.set(
      provider,
      setTimeout(() => void this.write(provider).then(done), SAVE_DELAY_MS),
    );
  }
  private async write(service: string) {
    clearTimeout(this.waiting.get(service));
    this.waiting.delete(service);
    const { token, base } = this.known[service];
    const saved = await rpc("save_account", service, token, base).catch(() => false);
    if (saved) this.unsaved.delete(service);
    else this.unsaved.add(service);
  }
  /** Saves the last changes before the plugin closes. */
  flush() {
    for (const service of [...this.waiting.keys()]) void this.write(service);
  }
}

export const accounts = new Accounts();
