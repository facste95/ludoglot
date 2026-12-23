import type { Choice } from "./ai";
import { call } from "@decky/api";
import { report, timed, type Settings } from "./session";
import type { Rules } from "./preferences";
import type { Catalog } from "./models";

const MODEL_LIST_TIMEOUT_MS = 20000;
export type SavedScreen = {
  name: string;
  skip: boolean;
  zones: { name: string; unit: "paragraph" | "line" | "ignore" }[];
};
type Methods = {
  screens: [[number], SavedScreen[]];
  save_screens: [[number, SavedScreen[]], boolean];
  input_devices: [[], string[]];
  record_shortcut: [["begin" | "poll" | "end"], number[] | null];
  list_models: [[Choice], string[]];
  catalog: [[], Catalog];
  learn_layout: [[], boolean];
  profile: [
    [number, string, number?],
    { settings: Settings; rules: Rules; automatic?: string[]; layouts?: number },
  ];
  install: [[string], boolean];
  uninstall: [[string], boolean];
  cancel_install: [[], boolean];
  save_rules: [[number, string, Rules, string[]], boolean];
};

export async function rpc<K extends keyof Methods>(
  name: K,
  ...args: Methods[K][0]
): Promise<Methods[K][1]> {
  try {
    return await timed(
      call<Methods[K][0], Methods[K][1]>(name, ...args),
      name === "list_models" ? MODEL_LIST_TIMEOUT_MS : undefined,
    );
  } catch (error) {
    report(name, error);
    throw error;
  }
}
