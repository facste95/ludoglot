import { call, definePlugin, routerHook } from "@decky/api";
import { useLayoutEffect, useRef, useSyncExternalStore } from "react";
import { accounts } from "./accounts";
import { afterClear } from "./display";
import { listenKeys } from "./keys";
import { Outline, Page, Subtitle } from "./overlay";
import { Panel } from "./panel";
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
    heartbeat: (id, hidden, snapshot, pressed) =>
      call<[number | null, boolean, boolean, boolean, boolean], Status>(
        "heartbeat",
        id,
        hidden,
        clear,
        snapshot,
        pressed,
      ),
  });
  let sleepSince: number | undefined;
  let focus: number | null = null;
  const keys = listenKeys(controller, () => focus, refresh);
  function refresh() {
    const { active, guide } = controller.snapshot();
    try {
      if (!active) keys.update();
      if (!active && !guide) return;
      sleepSince = asleep() ? (sleepSince ?? performance.now()) : undefined;
      if (active && sleepSince !== undefined && performance.now() - sleepSince < SLEEP_LIMIT_MS) {
        void controller.sleep();
        return;
      }
      const { id } = currentGame();
      if (!active) {
        if (guide?.game !== id) controller.preview();
        return;
      }
      void controller.tick(id, menuVisible() || focus !== id);
    } catch (error) {
      report("Steam", error);
      if (active) controller.stop("Game status unavailable");
      else controller.preview();
    }
  }
  const focusListener = SteamClient.System?.UI?.RegisterForFocusChangeEvents?.((event) => {
    focus = event.focusedApp?.appid ?? null;
    keys.retry();
    refresh();
  });
  const issue = focusListener ? "" : "Could not detect game focus";
  const timer = setInterval(refresh, HEARTBEAT_MS);
  const unsubscribe = controller.subscribe(keys.update);

  function Layer({ text }: { text: string }) {
    useOverlay();
    return <Subtitle key={text} position={controller.settings.position} text={text} />;
  }
  function Screen({ blocks }: { blocks: NonNullable<Status["blocks"]> }) {
    useOverlay();
    return <Page blocks={blocks} panels={controller.snapshot().panels} />;
  }
  function Guide({ box }: { box: number[] }) {
    useOverlay();
    return <Outline box={box} />;
  }
  function Overlay() {
    const { active, text, blocks, guide } = useSyncExternalStore(
      controller.subscribe,
      controller.snapshot,
    );
    const showing = Boolean(!issue && (active ? blocks?.length : guide));
    const anchor = useRef<HTMLSpanElement>(null);
    useLayoutEffect(() => {
      clear = false;
      const view = anchor.current?.ownerDocument.defaultView;
      if (showing || !view) return;
      return afterClear(view, (value) => {
        clear = value;
      });
    }, [showing]);
    if (showing && !active && guide) return <Guide box={guide.box} />;
    if (showing && blocks) return <Screen blocks={blocks} />;
    return active && text && !issue ? <Layer text={text} /> : <span hidden ref={anchor} />;
  }

  routerHook.addGlobalComponent("LudoglotSubtitles", Overlay);
  return {
    name: "Ludoglot",
    icon: <span>L</span>,
    content: <Panel controller={controller} issue={issue} />,
    onDismount() {
      unsubscribe();
      keys.release();
      accounts.flush();
      controller.connections = undefined;
      clearInterval(timer);
      focusListener?.unregister();
      routerHook.removeGlobalComponent("LudoglotSubtitles");
      controller.stop();
    },
  };
});
