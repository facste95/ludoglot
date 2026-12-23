import { BoundsFields } from "./bounds";
import { Options, readingPreset } from "./advanced";
import { Shortcuts } from "./shortcuts";
import { DeepAnalysis, LayoutTools, Screens } from "./deep";
import {
  pace,
  BALANCED,
  PRESETS,
  changeProvider,
  choice,
  canSend,
  localModel,
  needsConsent,
  recipient,
  type AI,
  type Choice,
} from "./ai";
import { Provider } from "./provider";
import { rpc } from "./rpc";
import { useQuickAccessVisible } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Glossary } from "./glossary";
import { canStart, type Rules } from "./preferences";
import { useCatalog, Models, names } from "./models";
import { areaFor, overlayPosition } from "./display";
import { type Controller, type Settings, START_DELAY, lastReading } from "./session";
import { currentGame, menuAvailable } from "./steam";

declare const LUDOGLOT_VERSION: string;

type Profile = {
  id: number;
  settings: Settings;
  rules: Rules;
  automatic?: string[];
};
const languageOptions = (languages: Record<string, string>) =>
  Object.entries(languages).map(([data, label]) => ({
    data,
    label: new Intl.DisplayNames(["en"], { type: "language" }).of(data) || label,
  }));

const GAME_POLL_MS = 500;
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
          setError(available ? "Profile unavailable." : "Local service unavailable.");
          return;
        }
        const saved = draft ?? next.settings;
        const settings: Settings = {
          ...saved,
          band: saved.band === "custom" ? "custom" : "whole",
        };
        const position = overlayPosition(settings.band, settings.position);
        setLoaded({
          id,
          settings: { ...settings, position },
          rules: next.rules,
          automatic: next.automatic,
        });
      })
      .catch(() => {
        if (!stale) setError("Profile unavailable.");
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
  const role = (key: "translation" | "analysis" | "layout", fallback: string) => {
    const v = saved?.[key];
    return v ? { ...choice(v.provider, v.model), effort: v.effort } : choice(fallback);
  };
  const roles =
    profile && controller.gameKey === profile.id && controller.connections
      ? controller.connections
      : {
          translation: role("translation", "local"),
          analysis: role("analysis", "off"),
          layout: role("layout", "off"),
        };
  function update(key: "translation" | "analysis" | "layout", value: Choice) {
    if (!profile) return;
    controller.connections = { ...roles, [key]: value };
    controller.gameKey = profile.id;
    redraw((n) => n + 1);
  }
  return { ...roles, layout: roles.layout ?? choice("off"), update };
}

export function Panel({ controller, issue }: { controller: Controller; issue: string }) {
  const visible = useQuickAccessVisible();
  const [downloadModel, setDownloadModel] = useState(controller.settings.model);
  const [game, setGame] = useState(currentGame);
  const [offline, setOffline] = useState(false);
  const { catalog, failure, refresh } = useCatalog(visible);
  const session = useSyncExternalStore(controller.subscribe, controller.snapshot);
  const outcome = session.active && session.diag ? lastReading(session.diag) : "";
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
  const { translation, analysis, layout, update } = useConnections(controller, profile);
  const picks = controller.picks;
  const proposals =
    picks?.game === (config.glossary ?? game.id) && picks?.target === config.target
      ? picks
      : undefined;
  const draftArea = session.guide?.game === game.id ? session.guide.box : undefined;
  // Keep the draft during a language reload, unless the controls become unavailable.
  useEffect(() => () => controller.preview(), [controller, game.id, visible, error]);
  const [images, setImages] = useState(false);
  const [queued, setQueued] = useState(false);
  useEffect(() => setQueued(false), [visible, session.active, session.suspended]);
  const opts = config.options ?? {};
  const display = "replace";
  const translator = translation.provider === "local" ? choice("local", config.model) : translation;
  const google = translator.provider === "google";
  const canLink = !google && (translator.provider !== "local" || translator.model === "gemma4-e2b");
  const linked = canLink && opts.linked === true;
  const deep = opts.deep === true;
  const reader = linked ? translator : layout;
  const needsImages = deep && !["off", "local"].includes(reader.provider);
  const allowJoint = !google && (translation.provider !== "local" || config.model !== "hy-mt3");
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
    translation: translator,
    ...(google ? { googleLimit: opts.googleLimit ?? 10000 } : {}),
    linked,
    analysis: linked ? choice("joint") : analysis,
    consent,
    layout: reader,
    deep,
    imageConsent: images,
    story: opts.story ?? ["characters", "setting", "context"],
    display,
    baseStyle: opts.baseStyle,
    timing: {
      ...pace(BALANCED, !remote),
      ...opts.timing,
    },
  };
  function updateRole(
    role: "translation" | "analysis" | "layout",
    value: Choice,
    patch: Partial<AI> = {},
  ) {
    revoke();
    const options = {
      ...opts,
      ...patch,
      [role]: { ...choice(value.provider, value.model), effort: value.effort },
    };
    if (role === "translation" && remote !== (value.provider !== "local") && ai.timing) {
      options.timing = changeProvider(ai.timing, remote);
    }
    if (role === "translation" &&
        (value.provider === "google" || (value.provider === "local" && value.model !== "gemma4-e2b")))
      options.linked = false;
    change({
      options,
      ...(role === "translation" && value.provider === "local" ? { model: value.model } : {}),
    });
    update(role, value);
  }

  function toggleDeep(on: boolean) {
    // The service that already translates is the simplest first choice.
    if (on && !linked && layout.provider === "off" && remote && canLink) {
      updateRole("layout", translation, { deep: true });
      return;
    }
    revoke();
    change({ options: { ...opts, deep: on } });
  }

  let conflict = "";
  try {
    localModel(ai);
  } catch {
    conflict = "Choose the same Qwen3 or Gemma model for both local roles.";
  }
  const unavailable = issue || (!menuAvailable() ? "Could not detect the Steam menu" : "");
  const required = new Set(
    [ai.translation, ai.analysis, ...(deep ? [reader] : [])]
      .filter((c) => c.provider === "local")
      .map((c) => c.model),
  );
  if (deep && reader.provider === "local") {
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
  const ready = !draftArea && !unavailable && !failure && profile && installed;
  const supported = ready && canSend(ai);
  function status() {
    if (session.active) return session.message || "Translating";
    if (unavailable || error || failure) return unavailable || error || failure;
    if (catalog?.busy) return "Installing";
    if (!game.id) return "Open an offline game.";
    if (!profile || !catalog) return "Loading…";
    if (draftArea) return "Confirm or cancel the selection.";
    if (conflict) return conflict;
    if (!allowJoint && ai.analysis.provider === "joint")
      return "Choose a separate context model or turn context off.";
    if (!installed) return "Install " + missing.map((m) => names[m] ?? m).join(", ") + ".";
    if (deep && reader.provider === "off") return "Choose a model for Deep analysis.";
    if (needsImages && !images) return "Allow image sharing.";
    if (!canSend({ ...ai, consent: true })) return "Check the service, endpoint, model and key.";
    if (needsConsent(ai) && !consent) return "Allow text sharing.";
    return "";
  }
  function start() {
    if (!game.id || currentGame().id !== game.id || !offline || !supported) return;
    revoke();
    void controller.start(game.id, offline, { ...config, ai });
  }
  return (
    <>
      <PanelSection title={`${game.name} · Ludoglot ${LUDOGLOT_VERSION}`}>
        {session.active && session.googleUsage && (
          <PanelSectionRow>
            <div role="status">
              Google · {session.googleUsage.characters.toLocaleString()}
              {session.googleUsage.limit ? " / " + session.googleUsage.limit.toLocaleString() : ""}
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
        {session.active && (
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
                controller.requestPage(true);
                setQueued(true);
              }}
            >
              Translate when the menu closes
            </ButtonItem>
          </PanelSectionRow>
        )}
        {!session.active && profile && needsImages && (
          <PanelSectionRow>
            <ToggleField
              label="Allow image sharing"
              description={
                "Deep analysis sends new screens and their text, for this session, to " +
                recipient(reader) +
                ". Charges may apply."
              }
              checked={images}
              onChange={setImages}
            />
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
            description={status()}
            disabled={!session.active && (!game.id || !offline || !supported)}
            onClick={() => (session.active ? controller.stop() : start())}
          >
            {session.active ? "Stop" : "Start"}
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      {session.active && session.layout && game.id && controller.owns(game.id) && (
        <LayoutTools
          layout={session.layout}
          automatic={!config.manual && !config.onInput}
          enabled={!session.suspended && config.options?.deep === true}
        />
      )}
      {!session.active && catalog && (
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
          {profile && (
            <AreaSettings
              key={profile.id}
              ai={ai}
              draft={draftArea}
              setDraft={(next) => {
                revoke();
                if (!next) controller.preview();
                else if (visible && currentGame().id === profile.id)
                  controller.preview({ game: profile.id, box: next });
              }}
              config={config}
              change={(next) => {
                revoke();
                change(next);
              }}
            />
          )}
          {profile && config.glossary !== 0 && <Screens key={profile.id} app={profile.id} />}
          {profile && (
            <DeepAnalysis
              enabled={deep}
              toggle={toggleDeep}
              linked={linked}
              value={layout}
              change={(v) => updateRole("layout", v)}
              catalog={catalog}
              automatic={!config.manual && !config.onInput}
            />
          )}
          <PanelSection title={profile ? "Languages" : undefined}>
            {profile && (
              <>
                <PanelSectionRow>
                  <DropdownItem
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
                  <DropdownItem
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
          </PanelSection>
          {profile && (
            <PanelSection title="Modes">
              <Provider
                value={ai.translation}
                catalog={catalog}
                local={config.model}
                change={(v) => updateRole("translation", v)}
              />
              {google && (
                <PanelSectionRow>
                  <DropdownItem
                    label="Character limit per session"
                    description="Counts attempted characters from Start to Stop. Google's monthly usage is separate."
                    selectedOption={ai.googleLimit}
                    rgOptions={[1000, 10000, 50000, 100000, 0].map((data) => ({
                      data, label: data ? data.toLocaleString() : "Unlimited",
                    }))}
                    onChange={({data}) => {
                      revoke();
                      change({options: {...opts, googleLimit: data}});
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
              {!linked && (
                <Provider
                  analysis
                  allowJoint={allowJoint || analysis.provider === "joint"}
                  value={ai.analysis}
                  catalog={catalog}
                  local={config.model}
                  change={(v) => updateRole("analysis", v)}
                />
              )}
              <Options
                ai={ai}
                manual={!!(config.manual || config.onInput)}
                anonymous={config.glossary === 0}
                change={(patch) => {
                  revoke();
                  change({ options: { ...opts, ...patch } });
                }}
              />
            </PanelSection>
          )}
          <PanelSection title="Installation on this Deck">
            {profile &&
              Array.from(required).map((id) => {
                const uses = [
                  ["Translation", ai.translation],
                  ["Context", ai.analysis],
                  ["Deep analysis", deep ? reader : choice("off")],
                ] as const;
                const label = uses
                  .filter(
                    ([, v]) =>
                      v.provider === "local" &&
                      (v.model === id || (id === "gemma-vision" && v.model === "gemma4-e2b")),
                  )
                  .map(([name]) => name)
                  .join(" · ");
                return (
                  <PanelSection key={id} title={label || "Text recognition"}>
                    <Models catalog={catalog} model={id} refresh={refresh} />
                  </PanelSection>
                );
              })}
            <PanelSectionRow>
              <DropdownItem
                label="Local catalog"
                selectedOption={downloadModel}
                rgOptions={Object.keys({
                  ...catalog.models,
                  ...(catalog.vision ? { "gemma-vision": catalog.vision } : {}),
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
            {game.id && profile && (
              <PanelSectionRow>
                <DropdownItem
                  label="Glossary profile"
                  selectedOption={config.glossary ?? game.id}
                  rgOptions={[
                    { data: game.id, label: "Automatic · " + game.name },
                    { data: 0, label: "No profile" },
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
          {game.id && profile && config.glossary !== 0 ? (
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
            />
          ) : null}
        </>
      )}
    </>
  );
}

function AreaSettings({
  ai,
  draft,
  setDraft,
  config,
  change,
}: {
  ai: AI;
  draft?: number[];
  setDraft: (value?: number[]) => void;
  config: Settings;
  change: (next: Partial<Settings>) => void;
}) {
  const preset = readingPreset(ai);
  const edit = () =>
    setDraft((config.area ?? [0.1, 0.2, 0.8, 0.6]).map((n) => Math.round(n * 100)));
  return (
    <PanelSection title="Screen">
      <PanelSectionRow>
        <DropdownItem
          label="Area to read"
          selectedOption={draft ? "custom" : config.band}
          rgOptions={[
            { data: "whole", label: "Entire screen" },
            { data: "custom", label: "Custom" },
          ]}
          onChange={(o) => {
            if (o.data === "custom") edit();
            else {
              setDraft(undefined);
              change({ band: o.data, area: undefined });
            }
          }}
        />
      </PanelSectionRow>
      {!draft && config.band === "custom" && (
        <PanelSectionRow>
          <ButtonItem onClick={edit}>Edit area</ButtonItem>
        </PanelSectionRow>
      )}
      {draft && (
        <>
          <PanelSectionRow>
            <div
              style={{
                position: "relative",
                width: "100%",
                aspectRatio: "16 / 10",
                background: "#101a26",
              }}
            >
              <div
                style={{
                  position: "absolute",
                  boxSizing: "border-box",
                  border: "2px solid #73d5ff",
                  background: "#167bb766",
                  left: draft[0] + "%",
                  top: draft[1] + "%",
                  width: draft[2] + "%",
                  height: draft[3] + "%",
                }}
              />
            </div>
          </PanelSectionRow>
          <BoundsFields
            values={draft}
            minSize={5}
            change={(i, n) => setDraft(draft.map((v, j) => (i === j ? n : v)))}
          />
          <PanelSectionRow>
            <ButtonItem
              onClick={() => {
                change({
                  band: "custom",
                  area: areaFor(draft[0], draft[1], draft[2], draft[3]),
                });
                setDraft(undefined);
              }}
            >
              Confirm area
            </ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem onClick={() => setDraft(undefined)}>Cancel</ButtonItem>
          </PanelSectionRow>
        </>
      )}
      <PanelSectionRow>
        <DropdownItem
          label="Reading preset"
          description={
            config.manual
              ? "Read on shortcut only."
              : config.onInput
                ? "Read after a button press."
                : "Read automatically at the selected pace."
          }
          selectedOption={config.manual ? 0 : config.onInput ? -2 : (preset ?? -1)}
          rgOptions={[
            { data: 0, label: "Manual" },
            { data: -2, label: "On input" },
            ...PRESETS.map((p) => ({ ...p, label: `Automatic · ${p.label}` })),
            ...(!preset ? [{ data: -1, label: "Custom" }] : []),
          ]}
          onChange={({ data }) =>
            change(
              data > 0
                ? {
                    manual: false,
                    onInput: false,
                    options: {
                      ...config.options,
                      timing: pace(data, ai.translation.provider === "local"),
                    },
                  }
                : { manual: data === 0, onInput: data === -2 },
            )
          }
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label="Enhanced OCR"
          description="Increase local contrast and enlarge small text before recognition. Uses more CPU and may slow down reading."
          checked={config.enhancedOCR === true}
          onChange={(enhancedOCR) => change({ enhancedOCR })}
        />
      </PanelSectionRow>
      <Shortcuts config={config} change={change} />
      {config.manual && (
        <PanelSectionRow>
          <div>
            Press to translate. Press again to hide the same page or read a new one. Choose buttons
            unused by the game.
          </div>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ToggleField
          label="Wait 5 seconds"
          checked={config.delay === START_DELAY}
          onChange={(on) => change({ delay: on ? START_DELAY : 0 })}
        />
      </PanelSectionRow>
    </PanelSection>
  );
}
