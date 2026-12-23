import { findModuleExport, Router } from "@decky/ui";
import { report } from "./session";

export function currentGame() {
  const app = Router.MainRunningApp;
  return { id: app?.appid ?? null, name: app?.display_name || "No game" };
}

export function menuAvailable(): boolean {
  const menu = Router.WindowStore?.GamepadUIMainWindowInstance?.MenuStore;
  return typeof menu?.IsAnySideMenuVisible === "function";
}

export function menuVisible(): boolean {
  const menu = Router.WindowStore?.GamepadUIMainWindowInstance?.MenuStore;
  return menu?.IsAnySideMenuVisible?.() !== false;
}

// Steam exposes no stable composition hook. Only request the notification layer,
// which leaves controller input with the game. Missing support blocks Start.
export function compositionHook(): ((level: number) => void) | undefined {
  try {
    return findModuleExport((value: unknown) => {
      if (typeof value !== "function") return false;
      const source = Function.prototype.toString.call(value);
      return (
        ["Add", "Change", "Remove"].every((verb) =>
          source.includes(`${verb}MinimumCompositionStateRequest`),
        ) && !source.includes("m_mapCompositionStateRequests")
      );
    });
  } catch (error) {
    report("Steam composition", error);
    return undefined;
  }
}
