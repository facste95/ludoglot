import { Navigation, Router } from "@decky/ui";
import { useLayoutEffect } from "react";

export function currentGame() {
  const app = Router.MainRunningApp;
  return { id: app?.appid ?? null, name: app?.display_name || "No game" };
}

/** Open a page of Steam, in the place of the current one if asked. */
export function navigate(path: string, replace = false) {
  const main = Router.WindowStore?.GamepadUIMainWindowInstance;
  if (main?.Navigate) main.Navigate(path, replace, false);
  else Navigation.Navigate(path);
}

/** Going back takes a while in Steam and would undo a step made after it: do one or the other. */
export function backToGame() {
  if (currentGame().id && Router.NavigateToRunningApp) Router.NavigateToRunningApp(true);
  else Navigation.NavigateBack();
}

export function menuAvailable(): boolean {
  const menu = Router.WindowStore?.GamepadUIMainWindowInstance?.MenuStore;
  return typeof menu?.IsAnySideMenuVisible === "function";
}

export function menuVisible(): boolean {
  const menu = Router.WindowStore?.GamepadUIMainWindowInstance?.MenuStore;
  return menu?.IsAnySideMenuVisible?.() !== false;
}

type CompositionStore = {
  AddMinimumCompositionStateRequest(level: number, owner: string): void;
  RemoveMinimumCompositionStateRequest(level: number, owner: string): void;
};
const NOTIFICATION = 1;
const OWNER = "Ludoglot";

function compositionStore(): CompositionStore | undefined {
  const main = Router.WindowStore?.GamepadUIMainWindowInstance as
    | { CompositionStateStore?: CompositionStore }
    | undefined;
  const store = main?.CompositionStateStore;
  return typeof store?.AddMinimumCompositionStateRequest === "function" &&
    typeof store.RemoveMinimumCompositionStateRequest === "function"
    ? store
    : undefined;
}

export const overlayAvailable = () => !!compositionStore();

/**
 * Keeps Steam drawing over the game while a component is on screen. The notification layer
 * leaves the controller to the game. Missing support blocks Start.
 */
export function useOverlay() {
  useLayoutEffect(() => {
    const store = compositionStore();
    store?.AddMinimumCompositionStateRequest(NOTIFICATION, OWNER);
    return () => store?.RemoveMinimumCompositionStateRequest(NOTIFICATION, OWNER);
  }, []);
}

/** From the request to sleep until the console is awake again. Steam without it is never asleep. */
export function asleep(): boolean {
  const { SuspendResumeStore: store } = window as { SuspendResumeStore?: { suspending?: boolean } };
  return store?.suspending === true;
}
