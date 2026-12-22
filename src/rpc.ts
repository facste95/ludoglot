import { call } from "@decky/api";
import { report, timed, type Settings } from "./session";
import type { Rules } from "./preferences";
import type { Catalog } from "./models";

type Methods = {
  catalog: [[], Catalog];
  profile: [[number, string], { settings: Settings; rules: Rules }];
  install: [[string], boolean];
  cancel_install: [[], boolean];
  save_rules: [[number, string, Rules], boolean];
};

export async function rpc<K extends keyof Methods>(
  name: K,
  ...args: Methods[K][0]
): Promise<Methods[K][1]> {
  try {
    return await timed(call<Methods[K][0], Methods[K][1]>(name, ...args));
  } catch (error) {
    report(name, error);
    throw error;
  }
}
