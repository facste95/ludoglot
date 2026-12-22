import { call, useQuickAccessVisible } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Glossary } from "./glossary";
import { canStart, type Rules } from "./preferences";
import { useCatalog, Models } from "./models";
import { overlayPosition } from "./display";
import { type Controller, type Settings, START_DELAY } from "./session";
import { currentGame, menuAvailable } from "./steam";

type Profile = { settings: Settings; rules: Rules };
const languageOptions = (languages: Record<string, string>) =>
  Object.entries(languages).map(([data, label]) => ({
    data,
    label: new Intl.DisplayNames(["it"], { type: "language" }).of(data) || label,
  }));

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
  const { catalog, failure, refresh } = useCatalog(visible);
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState("");
  const [target, setTarget] = useState("");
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
    setTarget("");
  }, [game.id, visible]);
  useEffect(() => {
    setReady(false);
    setProfile(undefined);
    setError("");
    if (!visible || !game.id || issue || session.active) return;
    let stale = false;
    const id = game.id;
    void Promise.all([controller.available(), call<[number, string], Profile>("profile", id, target)])
      .then(([available, next]) => {
        if (stale) return;
        if (!available || !next?.settings) throw Error();
        setProfile(next);
        setConfig((old) => (target ? { ...old, target } : next.settings));
        setReady(true);
      })
      .catch(() => {
        if (!stale) setError("Profilo non disponibile per questo gioco.");
      });
    return () => {
      stale = true;
    };
  }, [controller, game.id, visible, issue, target, session.active]);
  function change(next: Partial<Settings>) {
    const value = { ...config, ...next };
    value.position = overlayPosition(value.band, value.position);

    setConfig(value);
  }
  const unavailable = issue || (!menuAvailable() ? "Menu Steam non rilevabile" : "");
  const supported = !unavailable && ready && catalog && canStart(catalog, config.model);
  function start() {
    if (!game.id || currentGame().id !== game.id || !offline || !supported) return;
    setOffline(false);
    void controller.start(game.id, offline, config);
  }
  return (
    <>
      <PanelSection title={game.name}>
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
              unavailable ||
              error ||
              failure ||
              session.message ||
              (session.active ? "Traduzione in corso" : "") ||
              (!game.id
                ? "Apri un gioco offline."
                : !ready
                  ? "Caricamento…"
                  : !supported
                    ? "Installa il modello selezionato."
                    : "")
            }
            disabled={!session.active && (!game.id || !offline || !supported)}
            onClick={() => (session.active ? controller.stop() : start())}
          >
            {session.active ? "Ferma" : "Avvia"}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      {!session.active && !!game.id && catalog && profile && (
        <>
          <PanelSection title="Lingue e modello">
            <PanelSectionRow>
              <DropdownItem
                label="Lingua di partenza"
                selectedOption={config.source}
                rgOptions={languageOptions(catalog.sources)}
                onChange={(choice) => change({ source: choice.data })}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <DropdownItem
                label="Traduci in"
                selectedOption={config.target}
                rgOptions={languageOptions(catalog.targets)}
                onChange={(choice) => {
                  setOffline(false);
                  setTarget(choice.data);
                }}
              />
            </PanelSectionRow>
            <Models
              catalog={catalog}
              model={catalog.busy || config.model}
              change={(model) => {
                setOffline(false);
                change({ model });
              }}
              refresh={refresh}
            />
          </PanelSection>
          <PanelSection title="Sottotitoli">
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
                label="Mostra traduzione"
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
          </PanelSection>
          <Glossary
            key={game.id + "-" + config.target}
            id={game.id}
            target={config.target}
            initial={profile.rules}
          />
        </>
      )}
    </>
  );
}
