import { call, definePlugin, routerHook } from "@decky/api";
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { accounts } from "./accounts";
import { afterClear, notice } from "./display";
import { listenOpening } from "./keys";
import { Notice, Page, Subtitle } from "./overlay";
import { Panel } from "./panel";
import { areaRoute, cancelArea, checkArea, Picker } from "./picker";
import { Controller, report, type Settings, type Status } from "./session";
import { asleep, currentGame, menuVisible, useOverlay } from "./steam";

const HEARTBEAT_MS = 200;
/** A sleep that never comes must not leave the translation paused. */
const SLEEP_LIMIT_MS = 60_000;

export default definePlugin(() => {
  let clear = false;
  const controller = new Controller({
    available: () => call<[], boolean>("available"),
    start: (id, offline, settings) =>
      call<[number, boolean, Settings], Status>("start", id, offline, settings),
    stop: () => call("stop"),
    sleep: () => call<[], boolean>("sleep"),
    suspend: (on) => call<[boolean], boolean>("suspend", on),
    heartbeat: (id, hidden, snapshot) =>
      call<[number | null, boolean, boolean, boolean], Status>(
        "heartbeat",
        id,
        hidden,
        clear,
        snapshot,
      ),
  });
  let sleepSince: number | undefined;
  let focus: number | null = null;
  const opening = listenOpening(controller, () => focus);
  function refresh() {
    const { active } = controller.snapshot();
    try {
      if (!active) void opening.update();
      checkArea();
      if (!active) return;
      sleepSince = asleep() ? (sleepSince ?? performance.now()) : undefined;
      if (active && sleepSince !== undefined && performance.now() - sleepSince < SLEEP_LIMIT_MS) {
        void controller.sleep();
        return;
      }
      const { id } = currentGame();
      void controller.tick(id, menuVisible() || focus !== id);
    } catch (error) {
      report("Steam", error);
      if (active) controller.stop("Game status unavailable");
      else cancelArea();
    }
  }
  const focusListener = SteamClient.System?.UI?.RegisterForFocusChangeEvents?.((event) => {
    focus = event.focusedApp?.appid ?? null;
    opening.retry();
    refresh();
  });
  const issue = focusListener ? "" : "Could not detect game focus";
  const timer = setInterval(refresh, HEARTBEAT_MS);

  function Layer({ text }: { text: string }) {
    useOverlay();
    return <Subtitle key={text} position={controller.settings.position} text={text} />;
  }
  function Screen({ blocks }: { blocks: NonNullable<Status["blocks"]> }) {
    useOverlay();
    return <Page blocks={blocks} panels={controller.snapshot().panels} />;
  }
  function Message({ text }: { text: string }) {
    useOverlay();
    return <Notice text={text} />;
  }
  /** Some notices go away by themselves, so that they do not stay over the game. */
  function useNotice({ active, stage, blocks }: Status) {
    const [last, setLast] = useState<Status["stage"]>();
    const [expired, setExpired] = useState(false);
    const shown = notice(active && !blocks?.length ? stage : undefined, last, controller.settings);
    useEffect(() => {
      setExpired(false);
      const timer = shown?.ms ? setTimeout(() => setExpired(true), shown.ms) : undefined;
      return () => {
        clearTimeout(timer);
        setLast(stage);
      };
    }, [stage]);
    return expired ? "" : (shown?.text ?? "");
  }
  function Overlay() {
    const status = useSyncExternalStore(controller.subscribe, controller.snapshot);
    const { active, text, blocks } = status;
    const message = useNotice(status);
    const page = !!blocks?.length;
    const showing = !issue && active && (page || !!message);
    const anchor = useRef<HTMLSpanElement>(null);
    useLayoutEffect(() => {
      clear = false;
      const view = anchor.current?.ownerDocument.defaultView;
      if (showing || !view) return;
      return afterClear(view, (value) => {
        clear = value;
      });
    }, [showing]);
    if (showing) return page ? <Screen blocks={blocks} /> : <Message text={message} />;
    return active && text && !issue ? <Layer text={text} /> : <span hidden ref={anchor} />;
  }

  routerHook.addRoute(areaRoute, Picker);
  routerHook.addGlobalComponent("LudoglotSubtitles", Overlay);
  return {
    name: "Ludoglot",
    icon: <span>L</span>,
    content: <Panel controller={controller} issue={issue} />,
    onDismount() {
      cancelArea(false);
      routerHook.removeRoute(areaRoute);
      accounts.flush();
      controller.connections = undefined;
      clearInterval(timer);
      focusListener?.unregister();
      routerHook.removeGlobalComponent("LudoglotSubtitles");
      controller.stop();
    },
  };
});
