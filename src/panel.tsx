import { Options, VisualTools, defaultVisual } from "./advanced";
import { choice, canSend, localModel, needsConsent, recipient, type AI, type Choice } from "./ai";
import { Provider } from "./provider";
import { rpc } from "./rpc";
import { useQuickAccessVisible } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Glossary } from "./glossary";
import { canStart, type Rules } from "./preferences";
import { useCatalog, Models, names } from "./models";
import { overlayPosition } from "./display";
import { type Controller, type Settings, START_DELAY } from "./session";
import { currentGame, menuAvailable } from "./steam";

type Profile = { id: number; settings: Settings; rules: Rules };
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
  const [loaded, setLoaded] = useState<Profile>();
  const [error, setError] = useState("");
  const [revision, reload] = useState(0);
  const retry = () => reload((n) => n + 1);
  // A single snapshot owns the settings and rules. Never combine different games or languages.
  const profile = enabled && loaded?.id === id ? loaded : undefined;
  useEffect(() => {
    setLoaded(undefined);
    setError("");
    if (!enabled || !id) return;
    const draft = controller.drafts.get(id);
    let stale = false;
    void Promise.all([
      controller.available(),
      rpc("profile", id, draft?.target ?? "", draft?.glossary ?? id),
    ])
      .then(([available, next]) => {
        if (stale) return;
        if (!available || !next?.settings) {
          setError(available ? "Profilo non disponibile." : "Servizio locale non disponibile.");
          return;
        }
        const settings = draft ?? next.settings;
        const position = overlayPosition(settings.band, settings.position);
        setLoaded({
          id,
          settings: { ...settings, position },
          rules: next.rules,
        });
      })
      .catch(() => {
        if (!stale) setError("Profilo non disponibile.");
      });
    return () => {
      stale = true;
    };
  }, [controller, id, enabled, revision]);
  function change(next: Partial<Settings>) {
    if (!id || !profile || currentGame().id !== id) return;
    const value = { ...profile.settings, ...next };
    value.position = overlayPosition(value.band, value.position);
    controller.drafts.set(id, value);
    if (value.target === profile.settings.target && value.glossary === profile.settings.glossary)
      setLoaded({ ...profile, settings: value });
    else {
      setLoaded(undefined);
      retry();
    }
  }
  return {
    config: profile?.settings ?? controller.settings,
    profile,
    error,
    change,
    retry,
  };
}

function useConnections(controller: Controller, profile?: Profile) {
  const [, redraw] = useState(0);
  const saved = profile?.settings.options;
  const role = (key: "translation" | "analysis" | "graphics", fallback: string) => {
    const v = saved?.[key];
    return v ? { ...choice(v.provider, v.model), effort: v.effort } : choice(fallback);
  };
  const roles =
    profile && controller.gameKey === profile.id && controller.connections
      ? controller.connections
      : {
          translation: role("translation", "local"),
          analysis: role("analysis", "off"),
          graphics: role("graphics", "off"),
        };
  function update(key: "translation" | "analysis" | "graphics", value: Choice) {
    if (!profile) return;
    controller.connections = { ...roles, [key]: value };
    controller.gameKey = profile.id;
    redraw((n) => n + 1);
  }
  return { ...roles, graphics: roles.graphics ?? choice("off"), update };
}

export function Panel({ controller, issue }: { controller: Controller; issue: string }) {
  const visible = useQuickAccessVisible();
  const [downloadModel, setDownloadModel] = useState(controller.settings.model);
  const [game, setGame] = useState(currentGame);
  const [offline, setOffline] = useState(false);
  const { catalog, failure, refresh } = useCatalog(visible);
  const session = useSyncExternalStore(controller.subscribe, controller.snapshot);
  const { config, profile, error, change, retry } = useProfile(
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
  const { translation, analysis, graphics, update } = useConnections(controller, profile);
  const [images, setImages] = useState(false);
  const opts = config.options ?? {};
  const display = opts.display ?? "classic";
  const picture = display === "classic" ? choice("off") : graphics;
  const needsImages = !["off", "local"].includes(picture.provider);
  const allowJoint = translation.provider !== "local" || config.model !== "hy-mt3";
  const remote = translation.provider !== "local";
  const [consent, setConsent] = useState(false);
  useEffect(() => {
    setConsent(false);
    setImages(false);
  }, [game.id, visible]);
  function revoke() {
    setConsent(false);
    setImages(false);
    setOffline(false);
  }
  const ai: AI = {
    translation: translation.provider === "local" ? choice("local", config.model) : translation,
    analysis: !allowJoint && analysis.provider === "joint" ? choice("off") : analysis,
    consent,
    graphics: picture,
    imageConsent: images,
    story: opts.story ?? ["context"],
    display,
    visual: opts.visual ?? defaultVisual,
    timing: {
      ocr: [250, 4],
      translation: remote ? [1000, 60] : [0, 25],
      analysis: [3000, 60],
      graphics: [30000, 90],
      ...opts.timing,
    },
  };
  function updateRole(role: "translation" | "analysis" | "graphics", value: Choice) {
    revoke();
    const options = {
      ...opts,
      [role]: { ...choice(value.provider, value.model), effort: value.effort },
    };
    if (role === "translation" && value.provider !== translation.provider) {
      options.timing = {
        ...ai.timing,
        translation: value.provider === "local" ? [0, 25] : [1000, 60],
      };
    }
    change({ options });
    update(role, value);
  }
  let managed = config.model;
  let conflict = "";
  try {
    managed = localModel(ai);
  } catch {
    conflict = "Scegli lo stesso Qwen3 o Gemma per entrambi i ruoli locali.";
  }
  const unavailable = issue || (!menuAvailable() ? "Menu Steam non rilevabile" : "");
  const required = new Set(
    [ai.translation, ai.analysis, picture]
      .filter((c) => c.provider === "local")
      .map((c) => c.model),
  );
  if (picture.provider === "local") {
    required.delete("gemma4-e2b");
    required.add("gemma-vision");
  }
  if (!required.size) required.add("ocr-only");
  const missing = Array.from(required).filter(
    (m) =>
      !catalog ||
      !(m === "ocr-only"
        ? catalog.ocr?.installed
        : m === "gemma-vision"
          ? catalog.vision?.installed
          : canStart(catalog, m)),
  );
  const installed = catalog && !catalog.busy && !missing.length;
  const ready = !unavailable && !failure && profile && installed;
  const supported = ready && canSend(ai);
  function status() {
    if (session.active) return session.message || "Traduzione in corso";
    if (unavailable || error || failure) return unavailable || error || failure;
    if (catalog?.busy) return "Installazione in corso";
    if (!game.id) return "Apri un gioco offline.";
    if (!profile || !catalog) return "Caricamento…";
    if (conflict) return conflict;
    if (!installed) return "Installa " + missing.map((m) => names[m] ?? m).join(", ") + ".";
    if (needsImages && !images) return "Conferma l’invio di immagini.";
    if (!canSend({ ...ai, consent: true }))
      return "Verifica provider, indirizzo, modello e chiave.";
    if (needsConsent(ai) && !consent) return "Conferma l’invio del testo.";
    return "";
  }
  function start() {
    if (!game.id || currentGame().id !== game.id || !offline || !supported) return;
    revoke();
    void controller.start(game.id, offline, { ...config, ai });
  }
  return (
    <>
      <PanelSection title={game.name}>
        {!session.active && profile && needsImages && (
          <PanelSectionRow>
            <ToggleField
              label="Autorizzo l’invio di immagini"
              description={
                "Solo la fascia di gioco selezionata, per questa sessione, a " +
                recipient(picture) +
                ". Possibili costi."
              }
              checked={images}
              onChange={setImages}
            />
          </PanelSectionRow>
        )}
        {!session.active && profile && needsConsent(ai) && (
          <PanelSectionRow>
            <ToggleField
              label="Autorizzo l’invio per questa sessione"
              description={
                "Traduzione · " +
                recipient(ai.translation) +
                " · Analisi · " +
                recipient(analysis) +
                ". Testo, termini e contesto possono essere inviati ai servizi scelti. Possibili costi API."
              }
              checked={consent}
              onChange={setConsent}
            />
          </PanelSectionRow>
        )}
        {!session.active && (
          <PanelSectionRow>
            <ToggleField
              label="Confermo la partita offline"
              disabled={!game.id || !ready}
              checked={offline}
              onChange={setOffline}
            />
          </PanelSectionRow>
        )}
        {!session.active && session.message && (
          <PanelSectionRow>
            <div>Ultima sessione · {session.message}</div>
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
      {session.active && session.regions && <VisualTools key={session.layout} session={session} />}
      {!session.active && catalog && (
        <>
          {error && game.id ? (
            <PanelSection>
              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  onClick={() => {
                    if (game.id) controller.drafts.delete(game.id);
                    revoke();
                    retry();
                  }}
                >
                  Ricarica profilo salvato
                </ButtonItem>
              </PanelSectionRow>
            </PanelSection>
          ) : null}
          <PanelSection title={profile ? "Lingue" : undefined}>
            {profile && (
              <>
                <PanelSectionRow>
                  <DropdownItem
                    label="Lingua di partenza"
                    selectedOption={config.source}
                    rgOptions={languageOptions(catalog.sources)}
                    onChange={(choice) => {
                      revoke();
                      change({ source: choice.data });
                    }}
                  />
                </PanelSectionRow>
                <PanelSectionRow>
                  <DropdownItem
                    label="Traduci in"
                    selectedOption={config.target}
                    rgOptions={languageOptions(catalog.targets)}
                    onChange={(choice) => {
                      revoke();
                      change({ target: choice.data });
                    }}
                  />
                </PanelSectionRow>
              </>
            )}
          </PanelSection>
          {profile && (
            <>
              <Provider
                value={ai.translation}
                catalog={catalog}
                local={config.model}
                change={(v) => updateRole("translation", v)}
              />
              <Provider
                analysis
                allowJoint={allowJoint}
                value={ai.analysis}
                catalog={catalog}
                local={config.model}
                change={(v) => updateRole("analysis", v)}
              />
              <Options
                ai={ai}
                anonymous={config.glossary === 0}
                change={(patch) => {
                  revoke();
                  change({ options: { ...opts, ...patch } });
                }}
              />
              {display !== "classic" && (
                <Provider
                  graphics
                  value={graphics}
                  local={config.model}
                  catalog={catalog}
                  change={(v) => updateRole("graphics", v)}
                />
              )}
            </>
          )}
          <PanelSection title="Installazione sul Deck">
            <Models
              catalog={catalog}
              allowOcr={!profile}
              model={profile ? managed : downloadModel}
              change={
                !profile || translation.provider === "local"
                  ? (model) => {
                      revoke();
                      setDownloadModel(model);
                      if (profile) change({ model });
                    }
                  : undefined
              }
              refresh={refresh}
            />
            {profile &&
              Array.from(required)
                .filter((m) => m !== managed)
                .map((model) => (
                  <Models
                    key={model}
                    catalog={catalog}
                    model={model}
                    refresh={refresh}
                    allowOcr={false}
                  />
                ))}
            {game.id && profile && (
              <PanelSectionRow>
                <DropdownItem
                  label="Profilo glossario"
                  selectedOption={config.glossary ?? game.id}
                  rgOptions={[
                    { data: game.id, label: "Automatico · " + game.name },
                    { data: 0, label: "Senza profilo" },
                    ...(catalog.profiles ?? [])
                      .filter((n) => n !== game.id)
                      .map((data) => ({ data, label: "Steam · " + data })),
                  ]}
                  onChange={(v) => {
                    revoke();
                    change({ glossary: v.data });
                  }}
                />
              </PanelSectionRow>
            )}
          </PanelSection>
          {profile && (
            <SubtitleSettings
              config={config}
              change={(next) => {
                revoke();
                change(next);
              }}
            />
          )}
          {game.id && profile && config.glossary !== 0 ? (
            <Glossary
              key={game.id + "-" + config.target}
              id={config.glossary ?? game.id}
              gameId={game.id}
              picks={
                controller.picks?.game === (config.glossary ?? game.id) &&
                controller.picks?.target === config.target
                  ? controller.picks.terms
                  : undefined
              }
              target={config.target}
              initial={profile.rules}
              onSave={revoke}
            />
          ) : null}
        </>
      )}
    </>
  );
}

function SubtitleSettings({
  config,
  change,
}: {
  config: Settings;
  change: (next: Partial<Settings>) => void;
}) {
  return (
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
  );
}
