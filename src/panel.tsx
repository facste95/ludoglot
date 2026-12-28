import { useQuickAccessVisible } from "@decky/api";
import {
  ButtonItem,
  DialogButton,
  Focusable,
  NavEntryPositionPreferences,
  PanelSection,
  PanelSectionRow,
  ToggleField,
} from "@decky/ui";
import { useEffect, useState, useSyncExternalStore } from "react";
import { ContextOptions, ScreenOptions } from "./advanced";
import {
  type AI,
  BALANCED,
  type Choice,
  canSend,
  changeProvider,
  choice,
  localModel,
  needsConsent,
  pace,
  recipient,
} from "./ai";
import { AreaSettings } from "./area";
import { TranslationCache } from "./cache";
import { Glossary } from "./glossary";
import { Models, names, useCatalog } from "./models";
import { cancelArea, chooseArea, useEdit } from "./picker";
import { canStart } from "./preferences";
import { useConnections, useProfile } from "./profile";
import { Provider } from "./provider";
import { Select } from "./select";
import { type Controller, lastReading } from "./session";
import { Shortcuts } from "./shortcuts";
import { currentGame, menuAvailable, overlayAvailable } from "./steam";

declare const LUDOGLOT_VERSION: string;

const languageNames = new Intl.DisplayNames(["en"], { type: "language" });
const languageOptions = (languages: Record<string, string>) =>
  Object.entries(languages).map(([data, label]) => ({
    data,
    label: languageNames.of(data) || label,
  }));

const GAME_POLL_MS = 500;
const tabs = ["Play", "Screen", "Keys", "Model", "Words"] as const;
type Tab = (typeof tabs)[number];
let remembered: Tab = "Play";
export function Panel({ controller, issue }: { controller: Controller; issue: string }) {
  const visible = useQuickAccessVisible();
  const [downloadModel, setDownloadModel] = useState(controller.settings.model);
  const [game, setGame] = useState(currentGame);
  const [offline, setOffline] = useState(false);
  const { catalog, failure, refresh } = useCatalog(visible);
  const session = useSyncExternalStore(controller.subscribe, controller.snapshot);
  const outcome = session.active && session.diag ? lastReading(session.diag) : "";
  const { config, profile, error, change, retry, savedRules } = useProfile(
    controller,
    game.id,
    !session.active,
  );
  useEffect(() => {
    if (visible && error) retry();
  }, [visible]);
  useEffect(() => {
    if (!visible) return;
    // The same object, while the game is the same, does not draw the panel again.
    const update = () =>
      setGame((old) => {
        const next = currentGame();
        return old.id === next.id && old.name === next.name ? old : next;
      });
    update();
    const poll = setInterval(update, GAME_POLL_MS);
    return () => clearInterval(poll);
  }, [visible]);
  useEffect(() => {
    setOffline(false);
  }, [game.id, visible]);
  const { translation, analysis, unsaved, update } = useConnections(controller, profile);
  const picks = controller.picks;
  const proposals =
    picks?.game === (config.glossary ?? game.id) && picks?.target === config.target
      ? picks
      : undefined;
  const editing = useEdit();
  const draftArea = editing?.game === game.id;
  const [selected, select] = useState(remembered);
  function open(tab: Tab) {
    remembered = tab;
    select(tab);
  }
  const available: readonly Tab[] = game.id
    ? tabs
    : tabs.filter((t) => t === "Play" || t === "Model");
  const tab = session.active || !available.includes(selected) ? "Play" : selected;
  useEffect(() => {
    if (error && draftArea) cancelArea();
  }, [error, draftArea]);
  const [queued, setQueued] = useState(false);
  useEffect(() => setQueued(false), [visible, session.active, session.suspended]);
  const opts = config.options ?? {};
  const display = "replace";
  const translator = translation.provider === "local" ? choice("local", config.model) : translation;
  const google = translator.provider === "google";
  const canLink = !google && (translator.provider !== "local" || translator.model === "gemma4-e2b");
  const linked = canLink && opts.linked === true;
  const allowJoint = !google && (translation.provider !== "local" || config.model !== "hy-mt3");
  const remote = translation.provider !== "local";
  const [consent, setConsent] = useState(false);
  useEffect(() => {
    setConsent(false);
  }, [game.id, visible]);
  function revoke() {
    setConsent(false);
    setOffline(false);
  }
  const ai: AI = {
    translation: translator,
    ...(google ? { googleLimit: opts.googleLimit ?? 10000 } : {}),
    linked,
    analysis: linked ? choice("joint") : analysis,
    consent,
    story: opts.story ?? ["context"],
    display,
    baseStyle: opts.baseStyle,
    timing: {
      ...pace(BALANCED, !remote),
      ...opts.timing,
    },
  };
  function updateRole(role: "translation" | "analysis", value: Choice) {
    revoke();
    const options = {
      ...opts,
      // Exactly what is saved: typing a key must not look like a change.
      [role]: { provider: value.provider, model: value.model, effort: value.effort ?? "" },
    };
    if (role === "translation" && remote !== (value.provider !== "local") && ai.timing) {
      options.timing = changeProvider(ai.timing, remote);
    }
    if (
      opts.linked &&
      role === "translation" &&
      (value.provider === "google" || (value.provider === "local" && value.model !== "gemma4-e2b"))
    )
      options.linked = false;
    change({
      options,
      ...(role === "translation" && value.provider === "local" ? { model: value.model } : {}),
    });
    update(role, value);
  }

  let conflict = "";
  try {
    localModel(ai);
  } catch {
    conflict = "In Model, choose Qwen3 or Gemma for context.";
  }
  const unavailable =
    issue ||
    (!menuAvailable()
      ? "Could not detect the Steam menu"
      : !overlayAvailable()
        ? "Steam overlay unavailable"
        : "");
  const required = new Set(
    [ai.translation, ai.analysis].filter((c) => c.provider === "local").map((c) => c.model),
  );
  if (!required.size) required.add("ocr-only");
  const missing = Array.from(required).filter(
    (m) => !catalog || !(m === "ocr-only" ? catalog.ocr?.installed : canStart(catalog, m)),
  );
  const installed = catalog && !catalog.busy && !missing.length;
  const ready = !draftArea && !unavailable && !failure && profile?.rules && installed;
  const supported = ready && canSend(ai);
  function status() {
    if (session.active) return session.message || "Translating";
    if (unavailable || error || failure) return unavailable || error || failure;
    if (catalog?.busy) return "Installing";
    if (!game.id) return "Open an offline game.";
    if (!profile?.rules || !catalog) return "Loading…";
    if (draftArea) return "Confirm or cancel the area in Screen.";
    if (conflict) return conflict;
    if (!allowJoint && ai.analysis.provider === "joint")
      return "In Model, choose separate context or turn it off.";
    if (!installed) return `In Model, install ${missing.map((m) => names[m] ?? m).join(", ")}.`;
    if (!canSend({ ...ai, consent: true }))
      return "In Model, check the service, endpoint, model and key.";
    if (needsConsent(ai) && !consent) return "Allow text sharing.";
    return "";
  }
  const message = status();
  function start() {
    if (draftArea || !game.id || currentGame().id !== game.id || !offline || !supported) return;
    revoke();
    open("Play");
    void controller.start(game.id, offline, { ...config, ai });
  }
  const controls = {
    config,
    change: (next: Partial<typeof config>) => {
      revoke();
      change(next);
    },
  };
  const options = {
    ai,
    change: (patch: Partial<AI>) => controls.change({ options: { ...opts, ...patch } }),
  };
  return (
    <>
      <PanelSection title={`${game.name} · Ludoglot ${LUDOGLOT_VERSION}`}>
        {!session.active && (
          <PanelSectionRow>
            <Focusable
              role="tablist"
              flow-children="horizontal"
              // Enter at the open tab, not at the first.
              navEntryPreferPosition={NavEntryPositionPreferences.PREFERRED_CHILD}
              style={{ display: "flex", gap: 2, width: "100%" }}
            >
              {available.map((name) => (
                <DialogButton
                  key={name}
                  preferredFocus={tab === name}
                  {...{ role: "tab", "aria-selected": tab === name }}
                  style={{
                    flex: "1 1 auto",
                    width: "auto",
                    minWidth: 0,
                    height: 36,
                    padding: 0,
                    fontSize: 12,
                    fontWeight: tab === name ? 700 : 400,
                    boxShadow: tab === name ? "inset 0 -3px #79ddff" : undefined,
                  }}
                  onClick={() => open(name)}
                >
                  {name}
                </DialogButton>
              ))}
            </Focusable>
          </PanelSectionRow>
        )}
        {!session.active && game.id && controller.unsaved.has(game.id) && (
          <PanelSectionRow>
            <div role="alert">Could not save the last change. It lasts until Steam restarts.</div>
          </PanelSectionRow>
        )}
        {tab === "Play" && !game.id && !session.active && (
          <PanelSectionRow>
            Open an offline game to choose its settings. You can install local models in Model.
          </PanelSectionRow>
        )}
        {tab === "Play" && (!!game.id || session.active) && (
          <>
            {profile && catalog && (
              <>
                <PanelSectionRow>
                  <Select
                    label="Source language"
                    selectedOption={config.source}
                    rgOptions={languageOptions(catalog.sources)}
                    onChange={(choice) => {
                      revoke();
                      change({ source: choice.data });
                    }}
                  />
                </PanelSectionRow>
                <PanelSectionRow>
                  <Select
                    label="Translate to"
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
            {session.active && session.googleUsage && (
              <PanelSectionRow>
                <div role="status">
                  Google · {session.googleUsage.characters.toLocaleString()}
                  {session.googleUsage.limit
                    ? ` / ${session.googleUsage.limit.toLocaleString()}`
                    : ""}
                  {" characters this session"}
                  {session.googleUsage.blocked && " · Request blocked by limit"}
                </div>
              </PanelSectionRow>
            )}
            {outcome && (
              <PanelSectionRow>
                <div role="status">{outcome}</div>
              </PanelSectionRow>
            )}
            {session.active && (!controller.settings.manual || session.suspended) && (
              <PanelSectionRow>
                <ButtonItem onClick={() => void controller.suspend(!session.suspended)}>
                  {session.suspended ? "Show translation" : "Hide translation"}
                </ButtonItem>
              </PanelSectionRow>
            )}
            {session.active && !session.suspended && controller.settings.manual && (
              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  description={
                    queued
                      ? "Close the menu and return to the game."
                      : "If the shortcut does not work, use this button."
                  }
                  disabled={queued}
                  onClick={() => {
                    controller.requestPage();
                    setQueued(true);
                  }}
                >
                  Translate when the menu closes
                </ButtonItem>
              </PanelSectionRow>
            )}
            {!session.active && profile && needsConsent(ai) && (
              <PanelSectionRow>
                <ToggleField
                  label="Allow text sharing for this session"
                  description={
                    google && ["off", "local"].includes(ai.analysis.provider)
                      ? "Send recognized text to Google Translate. API charges may apply."
                      : "Translation · " +
                        recipient(ai.translation) +
                        " · Context · " +
                        recipient(ai.analysis) +
                        ". Text, terms and context may be sent to these services. API charges may apply."
                  }
                  disabled={draftArea}
                  checked={consent}
                  onChange={setConsent}
                />
              </PanelSectionRow>
            )}
            {!session.active && (
              <PanelSectionRow>
                <ToggleField
                  label="Confirm offline play"
                  description={
                    config.band === "custom" ? "Read the selected area" : "Read the entire screen"
                  }
                  disabled={!game.id || !ready}
                  checked={offline}
                  onChange={setOffline}
                />
              </PanelSectionRow>
            )}
            {!session.active && session.message && (
              <PanelSectionRow>
                <div>Last session · {session.message}</div>
              </PanelSectionRow>
            )}
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                description={message}
                disabled={!session.active && (!game.id || !offline || !supported)}
                onClick={() => (session.active ? controller.stop() : start())}
              >
                {session.active ? "Stop" : "Start"}
              </ButtonItem>
            </PanelSectionRow>
            {!session.active && message.startsWith("In Model") && (
              <PanelSectionRow>
                <ButtonItem onClick={() => open("Model")}>Go to Model</ButtonItem>
              </PanelSectionRow>
            )}
          </>
        )}
        {tab === "Screen" && draftArea && (
          <PanelSectionRow>
            <ButtonItem onClick={() => cancelArea()}>Cancel selection</ButtonItem>
          </PanelSectionRow>
        )}
      </PanelSection>
      {!session.active && (
        <>
          {error && game.id ? (
            <PanelSection>
              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  onClick={() => {
                    if (game.id) controller.drafts.delete(game.id);
                    if (controller.gameKey === game.id) controller.connections = undefined;
                    revoke();
                    retry();
                  }}
                >
                  Reload saved profile
                </ButtonItem>
              </PanelSectionRow>
            </PanelSection>
          ) : null}
          {profile && tab === "Screen" && !draftArea && (
            <>
              <AreaSettings
                {...controls}
                edit={() => {
                  revoke();
                  void chooseArea(controller, profile.id, config);
                }}
                ai={ai}
              />
              <ScreenOptions
                {...options}
                manual={!!(config.manual || config.onInput)}
                anonymous={config.glossary === 0}
              />
            </>
          )}
          {profile && tab === "Keys" && (
            <PanelSection>
              <Shortcuts key={profile.id} {...controls} />
            </PanelSection>
          )}
          {tab === "Model" && catalog && (
            <>
              {profile && (
                <>
                  <Provider
                    value={ai.translation}
                    unsaved={unsaved.has(ai.translation.provider)}
                    catalog={catalog}
                    local={config.model}
                    change={(v) => updateRole("translation", v)}
                  />
                  {(google || canLink) && (
                    <PanelSection>
                      {google && (
                        <PanelSectionRow>
                          <Select
                            label="Character limit per session"
                            description="Counts attempted characters from Start to Stop. Google's monthly usage is separate."
                            selectedOption={ai.googleLimit}
                            rgOptions={[1000, 10000, 50000, 100000, 0].map((data) => ({
                              data,
                              label: data ? data.toLocaleString() : "Unlimited",
                            }))}
                            onChange={({ data }) => {
                              revoke();
                              change({ options: { ...opts, googleLimit: data } });
                            }}
                          />
                        </PanelSectionRow>
                      )}
                      {canLink && (
                        <PanelSectionRow>
                          <ToggleField
                            label="One model for everything"
                            checked={linked}
                            onChange={(on) => {
                              revoke();
                              change({ options: { ...opts, linked: on } });
                            }}
                          />
                        </PanelSectionRow>
                      )}
                    </PanelSection>
                  )}
                  {!linked && (
                    <Provider
                      analysis
                      allowJoint={allowJoint || analysis.provider === "joint"}
                      value={ai.analysis}
                      unsaved={unsaved.has(ai.analysis.provider)}
                      catalog={catalog}
                      local={config.model}
                      change={(v) => updateRole("analysis", v)}
                    />
                  )}
                  <ContextOptions {...options} />
                </>
              )}
              {profile &&
                Array.from(required).map((id) => {
                  const uses = [
                    ["Translation", ai.translation],
                    ["Context", ai.analysis],
                  ] as const;
                  const label = uses
                    .filter(([, v]) => v.provider === "local" && v.model === id)
                    .map(([name]) => name)
                    .join(" · ");
                  return (
                    <PanelSection
                      key={id}
                      title={label ? `${label} · ${names[id] ?? id}` : "Text recognition"}
                    >
                      <Models catalog={catalog} model={id} refresh={refresh} />
                    </PanelSection>
                  );
                })}
              <PanelSection>
                <PanelSectionRow>
                  <Select
                    label="Local catalog"
                    selectedOption={downloadModel}
                    rgOptions={Object.keys({
                      ...catalog.models,
                      "ocr-only": catalog.ocr,
                    }).map((data) => ({ data, label: names[data] ?? data }))}
                    onChange={(o) => setDownloadModel(o.data)}
                  />
                </PanelSectionRow>
                {(!profile || !required.has(downloadModel)) && (
                  <Models
                    key={downloadModel}
                    catalog={catalog}
                    model={downloadModel}
                    refresh={refresh}
                  />
                )}
              </PanelSection>
            </>
          )}
          {tab === "Words" && catalog && profile && (
            <>
              <PanelSection>
                {game.id && profile && (
                  <PanelSectionRow>
                    <Select
                      label="Glossary profile"
                      selectedOption={config.glossary ?? game.id}
                      rgOptions={[
                        { data: game.id, label: `Automatic · ${game.name}` },
                        { data: 0, label: "No profile" },
                        ...(catalog.profiles ?? [])
                          .filter((n) => n !== game.id)
                          .map((data) => ({ data, label: `Steam · ${data}` })),
                      ]}
                      onChange={(v) => {
                        revoke();
                        change({ glossary: v.data });
                      }}
                    />
                  </PanelSectionRow>
                )}
              </PanelSection>
              {config.glossary !== 0 && (
                <TranslationCache key={`cache-${profile.id}`} id={profile.id} />
              )}
              {game.id && config.glossary !== 0 && profile.rules ? (
                <Glossary
                  key={[game.id, config.glossary ?? game.id, config.target].join("-")}
                  automatic={profile.automatic}
                  id={config.glossary ?? game.id}
                  gameId={game.id}
                  picks={proposals?.terms}
                  onAccept={(name) => {
                    delete proposals?.terms[name];
                  }}
                  target={config.target}
                  initial={profile.rules}
                  onSave={revoke}
                  onSaved={savedRules}
                />
              ) : null}
            </>
          )}
        </>
      )}
    </>
  );
}
