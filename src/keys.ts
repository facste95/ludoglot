import { Navigation, QuickAccessTab } from "@decky/ui";
import { binding, steamKeys } from "./display";
import { rpc } from "./rpc";
import { type Controller, report, type Settings } from "./session";
import { currentGame, menuVisible } from "./steam";

type Opening = Pick<Settings, "sessionShortcut" | "deviceKeys">;

/**
 * Before a session, wait for the shortcut that opens the panel. The plugin itself reads the
 * buttons, because Steam reports none to plugins while a game is in front.
 */
export function listenOpening(controller: Controller, focus: () => number | null) {
  let saved: { game: number; value?: Opening; failed?: boolean } | undefined;
  let asking = false;

  /** The shortcut of a game that is not being read, also when it is still a draft. */
  function chosen(id: number): Opening {
    const draft = controller.drafts.get(id);
    if (draft) return draft;
    if (saved?.game !== id) {
      const entry: typeof saved = { game: id };
      saved = entry;
      void rpc("profile", id, "")
        .then(({ settings }) => {
          entry.value = settings;
          entry.failed = !settings;
        })
        .catch(() => {
          entry.failed = true;
        });
    }
    return saved.value ?? {};
  }

  const inGame = (id: number | null): id is number =>
    !!id && id === focus() && id === currentGame().id && !menuVisible();

  return {
    async update() {
      const id = focus();
      if (asking || !inGame(id)) return;
      const value = chosen(id);
      const keys = value.deviceKeys?.sessionShortcut ?? [];
      const buttons = binding(value, "sessionShortcut");
      const native = typeof buttons === "object" && !Array.isArray(buttons);
      if (!keys.length && !native && !steamKeys(buttons).length) return;
      asking = true;
      try {
        // Every session needs its own confirmation, so a shortcut can only lead to it.
        if ((await rpc("opening", buttons, keys)) && inGame(id) && !controller.snapshot().active)
          Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky);
      } catch (error) {
        report("shortcut", error);
      } finally {
        asking = false;
      }
    },
    /** Ask again for a profile that could not be read. */
    retry() {
      if (saved?.failed) saved = undefined;
    },
  };
}
