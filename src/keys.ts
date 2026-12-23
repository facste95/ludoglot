import { Navigation, QuickAccessTab } from "@decky/ui";
import { buttons, chord, pauseBinding, type Shortcut, steamKeys } from "./display";
import { rpc } from "./rpc";
import { type Controller, report } from "./session";
import { currentGame, menuVisible } from "./steam";

type Press = (index: number, button: number, down: boolean) => void;

/** Listen to the buttons that Steam reports while the game is in front. Never send any. */
export function listenKeys(
  controller: Controller,
  focus: () => number | null,
  refresh: () => void,
) {
  let listener: { unregister(): void } | undefined;
  let mode: "session" | "idle" | undefined;
  let saved: { game: number; value?: Shortcut; failed?: boolean } | undefined;

  function inGame() {
    const id = focus();
    return id !== null && id === currentGame().id && !menuVisible();
  }

  function release() {
    mode = undefined;
    const previous = listener;
    listener = undefined;
    try {
      previous?.unregister();
    } catch (error) {
      report("shortcut", error);
    }
  }

  function listen(next: "session" | "idle", handler: () => Press) {
    if (mode === next) return;
    release();
    mode = next;
    const press = handler();
    try {
      listener = SteamClient.Input?.RegisterForControllerInputMessages?.((index, button, down) => {
        if (mode === next && inGame()) press(index, button, down);
      });
    } catch (error) {
      report("shortcut", error);
    }
  }

  function duringSession(): Press {
    const { shortcut = "upper", sessionShortcut = "panel", manual, onInput } = controller.settings;
    const stop = chord(sessionShortcut);
    const pause = chord(pauseBinding(controller.settings));
    let translate = chord(shortcut);
    let wasSuspended = controller.snapshot().suspended;
    const held = new Map<number, Set<number>>();
    return (index, button, down) => {
      if (stop(index, button, down)) return controller.stop();
      const toggled = pause(index, button, down);
      const { suspended } = controller.snapshot();
      if (wasSuspended !== suspended) {
        wasSuspended = suspended;
        translate = chord(shortcut);
        held.clear();
      }
      if (toggled) {
        void controller.suspend(!suspended).then(refresh);
        return;
      }
      if (suspended) return;
      const shot = manual && translate(index, button, down);
      const keys = held.get(index) ?? new Set<number>();
      if (!down) {
        keys.delete(button);
        return;
      }
      if (!buttons[button] || keys.has(button)) return;
      keys.add(button);
      held.set(index, keys);
      if (onInput || shot) {
        if (onInput) controller.press();
        else controller.requestPage();
        refresh();
      }
    };
  }

  /** The combination of a game that is not being read, also when it is still a draft. */
  function idleBinding(id: number): Shortcut {
    const draft = controller.drafts.get(id);
    if (draft) return draft.sessionShortcut ?? "panel";
    if (saved?.game !== id) {
      const entry: typeof saved = { game: id };
      saved = entry;
      void rpc("profile", id, "")
        .then(({ settings }) => {
          entry.value = settings?.sessionShortcut;
          entry.failed = !settings;
        })
        .catch(() => {
          entry.failed = true;
        });
    }
    return saved.value ?? "panel";
  }

  function whileIdle(id: number): Press {
    let value: Shortcut | undefined;
    let open = chord("panel");
    return (index, button, down) => {
      const now = idleBinding(id);
      if (now !== value) {
        value = now;
        open = chord(now);
      }
      if (!open(index, button, down)) return;
      // Every session needs its own confirmation, so a shortcut can only lead to it.
      try {
        Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky);
      } catch (error) {
        report("menu", error);
      }
    };
  }

  let idleGame: number | null = null;
  return {
    update() {
      if (controller.focused) return listen("session", duringSession);
      const id = controller.snapshot().active ? null : focus();
      if (!id || id !== currentGame().id || !steamKeys(idleBinding(id)).length) return release();
      if (mode === "idle" && idleGame !== id) release();
      idleGame = id;
      listen("idle", () => whileIdle(id));
    },
    /** Ask again for a profile that could not be read. */
    retry() {
      if (saved?.failed) saved = undefined;
    },
    release,
  };
}
