import { afterClear, buttons, chord, pauseBinding } from "./display";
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
    if (!controller.focused) return releaseKeys();
    if (listening) return;
    listening = true;
    const { shortcut = "upper", manual, onInput } = controller.settings;
    let translate = chord(shortcut);
    let wasSuspended = controller.snapshot().suspended;
    const pause = chord(pauseBinding(controller.settings));
    const held = new Map<number, Set<number>>();
    try {
      keys = SteamClient.Input?.RegisterForControllerInputMessages?.((index, button, down) => {
        if (!listening || menuVisible() || focus === null || focus !== currentGame().id) return;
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
      });
    } catch (error) {
      report("shortcut", error);
    }
  });

  function Layer({ text }: { text: string }) {
    useComposition?.(NOTIFICATION);
    return <Subtitle key={text} position={controller.settings.position} text={text} />;
  }
  function Screen({ blocks }: { blocks: NonNullable<Status["blocks"]> }) {
    useComposition?.(NOTIFICATION);
    return <Page blocks={blocks} panels={controller.snapshot().panels} />;
  }
  function Guide({ box }: { box: number[] }) {
    useComposition?.(NOTIFICATION);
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
