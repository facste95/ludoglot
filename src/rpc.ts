import { call } from "@decky/api";
import type { Choice } from "./ai";
import type { Shortcut } from "./display";
import type { Catalog } from "./models";
import type { Rules } from "./preferences";
import { report, type Settings, timed } from "./session";

const MODEL_LIST_TIMEOUT_MS = 20000;
/** What a service needs to answer. The address is only for the compatible one. */
export type Account = { token: string; base: string };
export type Cache = { cacheLimit: number; cacheCount: number };
type Methods = {
  picture: [[number], string];
  opening: [[Shortcut, number[]], boolean];
  record_shortcut: [["begin" | "poll" | "end"], number[] | null];
  list_models: [[Choice], string[]];
  catalog: [[string], Catalog];
  profile: [
    [number, string, (number | null)?, string?],
    { settings: Settings; rules: Rules; automatic?: string[] },
  ];
  save_profile: [[number, Settings], boolean];
  accounts: [[], Record<string, Account>];
  save_account: [[string, string, string], boolean];
  cache: [[number, (number | null)?, boolean?], Partial<Cache>];
  install: [[string, string], boolean];
  uninstall: [[string], boolean];
  cancel_install: [[], boolean];
  save_rules: [[number, string, Rules, string[], string], boolean];
};

export async function rpc<K extends keyof Methods>(
  name: K,
  ...args: Methods[K][0]
): Promise<Methods[K][1]> {
  try {
    return await timed(
      call<Methods[K][0], Methods[K][1]>(name, ...args),
      name === "picture" ? 10000 : name === "list_models" ? MODEL_LIST_TIMEOUT_MS : undefined,
    );
  } catch (error) {
    report(name, error);
    throw error;
  }
}
