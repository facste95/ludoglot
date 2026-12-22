import { call, definePlugin, routerHook, useQuickAccessVisible } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState, useSyncExternalStore } from "react";
import { type Band, type Position, overlayPosition } from "./display";
import { Subtitle } from "./overlay";
import { compositionHook, currentGame, menuVisible } from "./steam";

type SessionState = { active: boolean; message: string; text: string };
type Settings = { band: Band; position: Position; delay: number };
const initial = { active: false, text: "", message: "" };
const settings: Settings = { band: "bottom", position: "top", delay: 5 };
const options = [
  { data: "top", label: "In alto" },
  { data: "bottom", label: "In basso" },
];

export default definePlugin(() => {
  const useComposition = compositionHook();
  const listeners = new Set<() => void>();
  let state = initial;
  let focus: number | null = null;
  let revision = 0;
  let busy = false;
  function publish(value: SessionState) {
    state = value;
    for (const listener of listeners) listener();
  }
  const subscribe = (fn: () => void) => {
    listeners.add(fn);
    return () => listeners.delete(fn);
  };
  const useSession = () => useSyncExternalStore(subscribe, () => state);

  function stop(message = "") {
    ++revision;
    publish({ ...initial, message });
    void call("stop").catch(() => publish({ ...initial, message: "Verifica l’arresto del plugin" }));
  }

  const focusListener = SteamClient.System?.UI?.RegisterForFocusChangeEvents?.((event) => {
    focus = event.focusedApp?.appid ?? null;
  });
  const suspend = SteamClient.System?.RegisterForOnSuspendRequest?.(() => stop());
  const supported = Boolean(focusListener && suspend && useComposition);

  async function heartbeat() {
    if (!state.active || busy) return;
    const token = revision;
    busy = true;
    try {
      const { id } = currentGame();
      const hidden = menuVisible() || focus !== id;
      if (hidden && state.text) publish({ ...state, text: "" });
      const next = await call<[number | null, boolean], SessionState>("heartbeat", id, hidden);
      if (token === revision)
        publish({ ...next, text: hidden || menuVisible() || focus !== id ? "" : next.text });
    } catch {
      if (token === revision) stop("Connessione al gioco interrotta");
    } finally {
      busy = false;
    }
  }
  const timer = setInterval(heartbeat, 200);

  function Layer() {
    useComposition?.(1);
    const { text } = useSession();
    return (
      <Subtitle key={text} position={overlayPosition(settings.band, settings.position)} text={text} />
    );
  }

  function Overlay() {
    const { active, text } = useSession();
    return active && text && supported ? <Layer /> : null;
  }

  function Panel() {
    const visible = useQuickAccessVisible();
    const [game, setGame] = useState(currentGame);
    const [offline, setOffline] = useState(false);
    const [config, setConfig] = useState(settings);
    const session = useSession();
    useEffect(() => {
      if (!visible) return;
      const update = () => setGame(currentGame());
      update();
      const poll = setInterval(update, 500);
      return () => clearInterval(poll);
    }, [visible]);
    useEffect(() => {
      setOffline(false);
    }, [game.id, visible]);
    function change(next: Partial<Settings>) {
      const value = { ...config, ...next };
      value.position = overlayPosition(value.band, value.position);
      Object.assign(settings, value);
      setConfig(value);
    }
    async function start() {
      if (!game.id || currentGame().id !== game.id || !offline || !supported) return;
      const token = ++revision;
      setOffline(false);
      publish({ active: true, message: "Avvio…", text: "" });
      busy = true;
      try {
        const next = await call<[number, boolean, Settings], SessionState>(
          "start",
          game.id,
          offline,
          config,
        );
        if (token === revision) publish(next);
      } catch {
        if (token === revision) stop("Avvio non riuscito");
      } finally {
        busy = false;
      }
    }
    return (
      <PanelSection title={game.name}>
        <PanelSectionRow>
          <DropdownItem
            label="Area da leggere"
            disabled={session.active}
            selectedOption={config.band}
            rgOptions={[options[0], { data: "middle", label: "Al centro" }, options[1]]}
            onChange={(choice) => change({ band: choice.data })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem
            label="Traduzione"
            disabled={session.active || config.band !== "middle"}
            selectedOption={config.position}
            rgOptions={options}
            onChange={(choice) => change({ position: choice.data })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="Attendi 5 secondi"
            disabled={session.active}
            checked={config.delay === 5}
            onChange={(on) => change({ delay: on ? 5 : 0 })}
          />
        </PanelSectionRow>
        {!session.active && (
          <PanelSectionRow>
            <ToggleField
              label="Confermo la partita offline"
              disabled={!game.id || !supported}
              checked={offline}
              onChange={setOffline}
            />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            description={supported ? session.message : "Overlay Steam non disponibile"}
            disabled={!session.active && (!game.id || !offline || !supported)}
            onClick={() => (session.active ? stop() : void start())}
          >
            {session.active ? "Ferma" : "Avvia"}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  routerHook.addGlobalComponent("TranslateGameSubtitles", Overlay);
  return {
    name: "TranslateGame",
    icon: <span>TG</span>,
    content: <Panel />,
    onDismount() {
      clearInterval(timer);
      focusListener?.unregister();
      suspend?.unregister();
      routerHook.removeGlobalComponent("TranslateGameSubtitles");
      stop();
    },
  };
});
