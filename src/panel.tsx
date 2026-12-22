import { rpc } from "./rpc";
import { useQuickAccessVisible } from "@decky/api";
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

function useProfile(controller: Controller, id: number | null, enabled: boolean) {
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState("");
  const [config, setConfig] = useState(controller.settings);
  const [requested, setRequested] = useState<{ game: number; target: string }>();
  const target =
    requested?.game === id ? requested.target : (controller.drafts.get(id ?? 0)?.target ?? "");
  useEffect(() => {
    setProfile(undefined);
    setError("");
    if (!enabled || !id) return;
    let stale = false;
    void Promise.all([controller.available(), rpc("profile", id, target)])
      .then(([available, next]) => {
        if (stale) return;
        if (!available) {
          setError("Servizio locale non disponibile.");
          return;
        }
        if (!next?.settings) {
          setError("Profilo non disponibile.");
          return;
        }
        const settings = controller.drafts.get(id) ?? next.settings;
        setConfig({ ...settings, position: overlayPosition(settings.band, settings.position) });
        setProfile(next);
      })
      .catch(() => {
        if (!stale) setError("Profilo non disponibile. Riprova o cambia lingua.");
      });
    return () => {
      stale = true;
    };
  }, [controller, id, enabled, target]);
  function change(next: Partial<Settings>) {
    const value = { ...config, ...next };
    value.position = overlayPosition(value.band, value.position);
    if (id) {
      controller.drafts.set(id, value);
      if (next.target) setRequested({ game: id, target: next.target });
    }
    setConfig(value);
  }
  return { config, profile, error, change };
}

export function Panel({ controller, issue }: { controller: Controller; issue: string }) {
  const visible = useQuickAccessVisible();
  const [game, setGame] = useState(currentGame);
  const [offline, setOffline] = useState(false);
  const { catalog, failure, refresh } = useCatalog(visible);
  const session = useSyncExternalStore(controller.subscribe, controller.snapshot);
  const { config, profile, error, change } = useProfile(
    controller,
    game.id,
    visible && !session.active && !issue,
  );
  useEffect(() => {
    if (!visible) return;
    const update = () => setGame(currentGame());
    update();
    const poll = setInterval(update, GAME_POLL_MS);
    return () => clearInterval(poll);
  }, [visible]);
  useEffect(() => {
    setOffline(false);
  }, [game.id, visible]);
  const unavailable = issue || (!menuAvailable() ? "Menu Steam non rilevabile" : "");
  const supported = !unavailable && !failure && profile && catalog && canStart(catalog, config.model);
  function status() {
    if (session.active) return session.message || "Traduzione in corso";
    if (unavailable || error || failure) return unavailable || error || failure;
    if (catalog?.busy) return "Installazione in corso";
    if (!game.id) return "Apri un gioco offline.";
    if (!profile || !catalog) return "Caricamento…";
    return session.message || (supported ? "" : "Installa il modello selezionato.");
  }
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
            description={status()}
            disabled={!session.active && (!game.id || !offline || !supported)}
            onClick={() => (session.active ? controller.stop() : start())}
          >
            {session.active ? "Ferma" : "Avvia"}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      {!session.active && catalog && (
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
                  change({ target: choice.data });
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
                selectedOption={config.band}
                rgOptions={[options[0], { data: "middle", label: "Al centro" }, options[1]]}
                onChange={(choice) => change({ band: choice.data })}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <DropdownItem
                label="Mostra traduzione"
                disabled={config.band !== "middle"}
                selectedOption={config.position}
                rgOptions={options}
                onChange={(choice) => change({ position: choice.data })}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <ToggleField
                label="Attendi 5 secondi"
                checked={config.delay === START_DELAY}
                onChange={(on) => change({ delay: on ? START_DELAY : 0 })}
              />
            </PanelSectionRow>
          </PanelSection>
          {game.id && profile ? (
            <Glossary
              key={game.id + "-" + config.target}
              id={game.id}
              target={config.target}
              initial={profile.rules}
            />
          ) : null}
        </>
      )}
    </>
  );
}
