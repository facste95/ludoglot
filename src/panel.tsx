import { call, useQuickAccessVisible } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState, useSyncExternalStore } from "react";
import { overlayPosition } from "./display";
import { type Controller, type Settings, report } from "./session";
import { currentGame } from "./steam";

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
    const poll = setInterval(update, 500);
    return () => clearInterval(poll);
  }, [visible]);
  useEffect(() => {
    setOffline(false);
    if (!visible || !game.id || issue) return;
    let stale = false;
    setReady(false);
    void call<[], boolean>("available")
      .then((value) => {
        if (!stale) setReady(value === true);
      })
      .catch((error) => report("available", error));
    return () => {
      stale = true;
    };
  }, [game.id, visible, issue]);
  function change(next: Partial<Settings>) {
    const value = { ...config, ...next };
    value.position = overlayPosition(value.band, value.position);

    setConfig(value);
  }
  const supported = !issue && ready;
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
          description={
            issue || session.message || (!ready && game.id ? "Servizio locale non disponibile" : "")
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
