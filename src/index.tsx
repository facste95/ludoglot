import { call, definePlugin, routerHook } from "@decky/api";
import { useSyncExternalStore } from "react";
import { Subtitle } from "./overlay";
import { Panel } from "./panel";
import { Controller, report, type Settings, type Status } from "./session";
import { compositionHook, currentGame, menuVisible } from "./steam";

const HEARTBEAT_MS = 200;
const NOTIFICATION = 1;

export default definePlugin(() => {
  const controller = new Controller({
    available: () => call<[], boolean>("available"),
    start: (id, offline, settings) =>
      call<[number, boolean, Settings], Status>("start", id, offline, settings),
    stop: () => call("stop"),
    heartbeat: (id, hidden) => call<[number | null, boolean], Status>("heartbeat", id, hidden),
  });
  const useComposition = compositionHook();
  let focus: number | null = null;
  function refresh() {
    if (!controller.snapshot().active) return;
    try {
      const { id } = currentGame();
      void controller.tick(id, menuVisible() || focus !== id);
    } catch (error) {
      report("Steam", error);
      controller.stop("Stato del gioco non disponibile");
    }
  }
  const focusListener = SteamClient.System?.UI?.RegisterForFocusChangeEvents?.((event) => {
    focus = event.focusedApp?.appid ?? null;
    refresh();
  });
  const suspend = SteamClient.System?.RegisterForOnSuspendRequest?.(() => controller.stop());
  const issue = !focusListener
    ? "Primo piano non rilevabile"
    : !suspend
      ? "Sospensione non rilevabile"
      : !useComposition
        ? "Overlay Steam non disponibile"
        : "";
  const timer = setInterval(refresh, HEARTBEAT_MS);

  function Layer({ text, style }: { text: string; style?: Status["style"] }) {
    useComposition?.(NOTIFICATION);
    return (
      <Subtitle key={text} position={controller.settings.position} text={text} appearance={style} />
    );
  }
  function Overlay() {
    const { active, text, style, replace } = useSyncExternalStore(
      controller.subscribe,
      controller.snapshot,
    );
    return active && text && !issue ? (
      <Layer text={text} style={replace && style ? { ...style, replace } : style} />
    ) : null;
  }

  routerHook.addGlobalComponent("TranslateGameSubtitles", Overlay);
  return {
    name: "TranslateGame",
    icon: <span>TG</span>,
    content: <Panel controller={controller} issue={issue} />,
    onDismount() {
      controller.connections = undefined;
      clearInterval(timer);
      focusListener?.unregister();
      suspend?.unregister();
      routerHook.removeGlobalComponent("TranslateGameSubtitles");
      controller.stop();
    },
  };
});
