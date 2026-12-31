import { call, definePlugin, routerHook } from "@decky/api";
import { PanelSection, PanelSectionRow } from "@decky/ui";
import {
  type ComponentProps,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { accounts } from "./accounts";
import { afterClear, notice } from "./display";
import { listenOpening } from "./keys";
import { Notice, Page, Subtitle } from "./overlay";
import { Panel } from "./panel";
import { areaRoute, cancelArea, checkArea, Picker } from "./picker";
import { Controller, report, type Settings, type Status } from "./session";
import { settingsPage, settingsRoute } from "./settings";
import { asleep, currentGame, menuVisible, useOverlay } from "./steam";
import { Icon } from "./theme";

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
  function Screen({ blocks, text }: { blocks: NonNullable<Status["blocks"]>; text: string }) {
    useOverlay();
    return (
      <>
        <Page blocks={blocks} panels={controller.snapshot().panels} />
        {text && <Notice text={text} />}
      </>
    );
  }
  function Message({ text }: { text: string }) {
    useOverlay();
    return <Notice text={text} />;
  }
  /** Some notices go away by themselves, so that they do not stay over the game. */
  function useNotice({ active, stage, blocks, refusal }: Status) {
    const [last, setLast] = useState<Status["stage"]>();
    const [expired, setExpired] = useState(false);
    // Automatic translation is refused at every reading until the pause ends. Say it once.
    const [told, setTold] = useState(false);
    const shown = notice(
      // With a page on screen, only a refusal explains why a part of it is missing.
      active && (!blocks?.length || stage === "refused") ? stage : undefined,
      last,
      controller.settings,
      refusal,
    );
    useEffect(() => {
      setExpired(false);
      const timer = shown?.ms
        ? setTimeout(() => {
            setExpired(true);
            if (stage === "refused") setTold(true);
          }, shown.ms)
        : undefined;
      return () => {
        clearTimeout(timer);
        setLast(stage);
      };
    }, [stage]);
    useEffect(() => {
      if (!refusal) setTold(false);
    }, [refusal]);
    return expired || (told && stage === "refused") ? "" : (shown?.text ?? "");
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
    if (showing)
      return page ? <Screen blocks={blocks} text={message} /> : <Message text={message} />;
    return active && text && !issue ? <Layer text={text} /> : <span hidden ref={anchor} />;
  }

  // Decky keeps drawing a panel that was open during an update: it is the one of the old version.
  let closed = false;
  const watchers = new Set<() => void>();
  function watchClosed(changed: () => void) {
    watchers.add(changed);
    return () => watchers.delete(changed);
  }
  function Content(panel: ComponentProps<typeof Panel>) {
    if (useSyncExternalStore(watchClosed, () => closed))
      return (
        <PanelSection title="Ludoglot">
          <PanelSectionRow>
            Ludoglot was updated or restarted. Go back and open it again.
          </PanelSectionRow>
        </PanelSection>
      );
    return <Panel {...panel} />;
  }

  const settings = settingsPage(controller);
  routerHook.addRoute(settingsRoute, settings.Page);
  routerHook.addRoute(areaRoute, () => <Picker onReturn={() => settings.open("Reading", true)} />);
  routerHook.addGlobalComponent("LudoglotSubtitles", Overlay);
  return {
    name: "Ludoglot",
    icon: <Icon />,
    content: (
      <Content controller={controller} issue={issue} openSettings={() => settings.open("Model")} />
    ),
    onDismount() {
      closed = true;
      cancelArea(false);
      routerHook.removeRoute(areaRoute);
      routerHook.removeRoute(settingsRoute);
      accounts.flush();
      clearInterval(timer);
      focusListener?.unregister();
      routerHook.removeGlobalComponent("LudoglotSubtitles");
      controller.stop();
      for (const changed of watchers) changed();
    },
  };
});
