import { useQuickAccessVisible } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState, useSyncExternalStore } from "react";
import { overlayPosition } from "./display";
import { type Controller, type Settings, START_DELAY } from "./session";
import { currentGame, menuAvailable } from "./steam";

const GAME_POLL_MS = 500;
const options = [
  { data: "top", label: "In alto" },
  { data: "bottom", label: "In basso" },
];

export function Panel({ controller, issue }: { controller: Controller; issue: string }) {
  const [ready, setReady] = useState(false);
  const visible = useQuickAccessVisible();
  const [game, setGame] = useState(currentGame);
  const [offline, setOffline] = useState(false);
  const [config, setConfig] = useState(controller.settings);
  const session = useSyncExternalStore(controller.subscribe, controller.snapshot);
  useEffect(() => {
    if (!visible) return;
    const update = () => setGame(currentGame());
    update();
    const poll = setInterval(update, GAME_POLL_MS);
    return () => clearInterval(poll);
  }, [visible]);
  useEffect(() => {
    setOffline(false);
    if (!visible || !game.id || issue) return;
    let stale = false;
    setReady(false);
    void controller.available().then((value) => {
      if (!stale) setReady(value === true);
    });
    return () => {
      stale = true;
    };
  }, [controller, game.id, visible, issue]);
  function change(next: Partial<Settings>) {
    const value = { ...config, ...next };
    value.position = overlayPosition(value.band, value.position);

    setConfig(value);
  }
  const unavailable = issue || (!menuAvailable() ? "Menu Steam non rilevabile" : "");
  const supported = !unavailable && ready;
  function start() {
    if (!game.id || currentGame().id !== game.id || !offline || !supported) return;
    setOffline(false);
    void controller.start(game.id, offline, config);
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
          checked={config.delay === START_DELAY}
          onChange={(on) => change({ delay: on ? START_DELAY : 0 })}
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
          description={
            unavailable || session.message || (!ready && game.id ? "Servizio locale non disponibile" : "")
          }
          disabled={!session.active && (!game.id || !offline || !supported)}
          onClick={() => (session.active ? controller.stop() : void start())}
        >
          {session.active ? "Ferma" : "Avvia"}
        </ButtonItem>
      </PanelSectionRow>
    </PanelSection>
  );
}
