import { afterClear, chord } from "./display";
import { call, definePlugin, routerHook } from "@decky/api";
import { useLayoutEffect, useRef, useSyncExternalStore } from "react";
import { Outline, Page, Subtitle } from "./overlay";
import { Panel } from "./panel";
import { Controller, report, type Settings, type Status } from "./session";
import { compositionHook, currentGame, menuVisible } from "./steam";

const HEARTBEAT_MS = 200;
const NOTIFICATION = 1;

export default definePlugin(() => {
  let clear = false;
  const controller = new Controller({
    available: () => call<[], boolean>("available"),
    start: (id, offline, settings) =>
      call<[number, boolean, Settings], Status>("start", id, offline, settings),
    stop: () => call("stop"),
    heartbeat: (id, hidden, snapshot) =>
      call<[number | null, boolean, boolean, boolean], Status>(
        "heartbeat",
        id,
        hidden,
        clear,
        snapshot,
      ),
  });
  const useComposition = compositionHook();
  let focus: number | null = null;
  function refresh() {
    const { active, guide } = controller.snapshot();
    if (!active && !guide) return;
    try {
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
    refresh();
  });
  const suspend = SteamClient.System?.RegisterForOnSuspendRequest?.(() => controller.stop());
  const issue = !focusListener
    ? "Could not detect game focus"
    : !suspend
      ? "Could not detect sleep mode"
      : !useComposition
        ? "Steam overlay unavailable"
        : "";
  const timer = setInterval(refresh, HEARTBEAT_MS);
  let keys: { unregister(): void } | undefined;
  let listening = false;
  function releaseKeys() {
    listening = false;
    const previous = keys;
    keys = undefined;
    try {
      previous?.unregister();
    } catch (error) {
      report("shortcut", error);
    }
  }
  const unsubscribe = controller.subscribe(() => {
    const { manual, shortcut = "upper" } = controller.settings;
    const { active: running, canSnap } = controller.snapshot();
    const active = running && canSnap && manual && shortcut !== "panel";
    if (!active) return releaseKeys();
    if (listening) return;
    listening = true;
    const pressed = chord(shortcut);
    try {
      keys = SteamClient.Input?.RegisterForControllerInputMessages?.((index, button, down) => {
        if (!listening || !pressed(index, button, down)) return;
        if (!menuVisible() && focus !== null && focus === currentGame().id) {
          controller.requestPage();
          refresh();
        }
      });
    } catch (error) {
      report("shortcut", error);
    }
  });

  function Layer({ text, style }: { text: string; style?: Status["style"] }) {
    useComposition?.(NOTIFICATION);
    return (
      <Subtitle key={text} position={controller.settings.position} text={text} appearance={style} />
    );
  }
  function Screen({ blocks }: { blocks: NonNullable<Status["blocks"]> }) {
    useComposition?.(NOTIFICATION);
    return <Page blocks={blocks} />;
  }
  function Guide({ box }: { box: number[] }) {
    useComposition?.(NOTIFICATION);
    return <Outline box={box} />;
  }
  function Overlay() {
    const { active, text, style, replace, blocks, guide } = useSyncExternalStore(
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
    return active && text && !issue ? (
      <Layer text={text} style={replace && style ? { ...style, replace } : style} />
    ) : (
      <span hidden ref={anchor} />
    );
  }

  routerHook.addGlobalComponent("LudoglotSubtitles", Overlay);
  return {
    name: "Ludoglot",
    icon: <span>L</span>,
    content: <Panel controller={controller} issue={issue} />,
    onDismount() {
      unsubscribe();
      releaseKeys();
      controller.connections = undefined;
      clearInterval(timer);
      focusListener?.unregister();
      suspend?.unregister();
      routerHook.removeGlobalComponent("LudoglotSubtitles");
      controller.stop();
    },
  };
});
