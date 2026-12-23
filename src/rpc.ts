import type { Choice } from "./ai";
import { call } from "@decky/api";
import { report, timed, type Region, type Settings } from "./session";
import type { Rules } from "./preferences";
import type { Catalog } from "./models";

const MODEL_LIST_TIMEOUT_MS = 20000;
export type Regions = Region[];
export type StyleLibrary = Record<string, Regions>;
export type StyleProfile = { styles?: StyleLibrary; stylesUnavailable?: boolean };
type Methods = {
  list_models: [[Choice], string[]];
  catalog: [[], Catalog];
  analyze: [[], boolean];
  correct: [[string, Regions, Regions], boolean];
  save_styles: [[number, string, Regions, Regions], boolean];
  profile: [
    [number, string, number?],
    StyleProfile & { settings: Settings; rules: Rules; automatic?: string[] },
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
