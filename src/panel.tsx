import { useQuickAccessVisible } from "@decky/api";
import { ButtonItem, DialogButton, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { nextAction, small } from "./action";
import { canSend, isGoogle, localModel, needsConsent, recipient, UNOFFICIAL } from "./ai";
import { WhenToTranslate } from "./area";
import { languageName, languageOptions, useSteamLanguage } from "./languages";
import { catalogItem, names } from "./models";
import { cancelArea, useEdit } from "./picker";
import { canStart, pair } from "./preferences";
import { Select } from "./select";
import { type Controller, lastReading } from "./session";
import { useSetup } from "./setup";
import { ShortcutHints } from "./shortcuts";
import { currentGame, menuAvailable, overlayAvailable } from "./steam";

import { muted, singleLine } from "./theme";

export function Panel({
  controller,
  issue,
  openSettings,
}: {
  controller: Controller;
  issue: string;
  openSettings: () => void;
}) {
  const visible = useQuickAccessVisible();
  const {
    game,
    config,
    profile,
    session,
    catalog,
    languages,
    failure,
    installer,
    error,
    reload,
    warning,
    change,
    ai,
    allowJoint,
    required,
  } = useSetup(controller, visible);
  const translator = ai.translation;
  const remote = translator.provider !== "local";
  const google = isGoogle(translator.provider);
  const metered = translator.provider === "google";
  const inSteam = useSteamLanguage(visible ? game.id : null);
  const offline = profile?.settings.offline === true;
  const outcome = session.active && session.diag ? lastReading(session.diag) : "";
  const editing = useEdit();
  const draftArea = editing?.game === game.id;
  useEffect(() => {
    if (error && draftArea) cancelArea();
  }, [error, draftArea]);
  const [queued, setQueued] = useState(false);
  useEffect(() => setQueued(false), [visible, session.active, session.suspended]);
  const { consent, setConsent } = controller;
  useEffect(() => {
    setConsent(false);
    return () => setConsent(false);
  }, [game.id, visible, setConsent]);
  function settings() {
    setConsent(false);
    if (draftArea) cancelArea();
    openSettings();
  }
  const unavailable =
    issue ||
    (!menuAvailable()
      ? "Could not detect the Steam menu"
      : !overlayAvailable()
        ? "Steam overlay unavailable"
        : "");
  const missing = Array.from(required).filter(
    (m) => !catalog || !(m === "ocr-only" ? catalog.ocr?.installed : canStart(catalog, m)),
  );
  const model = remote ? "ocr-only" : translator.model;
  const item = catalog && catalogItem(catalog, model);
  const download =
    catalog && item && missing.includes(model)
      ? {
          name: names[model] ?? model,
          needed: item.needed,
          free: catalog.free,
          small: small(item, languageName(catalog.source)),
        }
      : undefined;
  const blocked =
    unavailable ||
    error ||
    failure ||
    (!catalog || (game.id && !profile?.rules)
      ? "Loading…"
      : draftArea
        ? "Confirm or cancel the area in Reading."
        : "");
  function setup() {
    try {
      localModel(ai);
    } catch {
      return "In Model, choose Qwen3 or Gemma for context.";
    }
    if (!allowJoint && ai.analysis.provider === "joint")
      return "In Model, choose separate context or turn it off.";
    if (missing.length) return `In Model, install ${missing.map((m) => names[m] ?? m).join(", ")}.`;
    if (!canSend({ ...ai, consent: true }))
      return "In Model, check the service, endpoint, model and key.";
    return "";
  }
  const action = nextAction({
    active: session.active,
    message: session.active ? session.message : (catalog?.message ?? ""),
    blocked,
    progress: catalog?.busy ? catalog.progress : undefined,
    download,
    failure: installer.issue(model),
    setup: setup(),
    game: !!game.id,
    consent: !needsConsent(ai) || consent,
    offline,
  });
  const showAction =
    !!game.id || session.active || action.kind === "download" || action.kind === "cancel";
  const settingsButton = useRef<HTMLDivElement>(null);
  const actionFocused = useRef(false);
  useLayoutEffect(() => {
    if (showAction && visible) return;
    if (visible && actionFocused.current) settingsButton.current?.focus();
    actionFocused.current = false;
  }, [showAction, visible]);
  const disabled = action.disabled || (action.kind !== "stop" && installer.pending);
  function perform() {
    if (disabled) return;
    switch (action.kind) {
      case "stop":
        return controller.stop();
      case "cancel":
      case "download":
        return void installer.run(model);
      case "model":
        return settings();
      case "start":
        if (!game.id || currentGame().id !== game.id) return;
        setConsent(false);
        void controller.start(game.id, offline, { ...config, ai: { ...ai, consent } });
    }
  }

  return (
    <PanelSection>
      <style>{`
.ludo-action :is(button,[role=button],.DialogButton) {background:var(--action)!important;color:white!important}
.ludo-action :is(:focus,.gpfocus) {outline:3px solid white;outline-offset:2px}
`}</style>
      <strong style={{ ...singleLine, marginBottom: 8 }}>{game.name}</strong>
      {!session.active && warning && (
        <PanelSectionRow>
          <div role="alert">{warning}</div>
        </PanelSectionRow>
      )}
      {!game.id && !session.active && (
        <PanelSectionRow>
          {blocked || "Open an offline game to choose its settings."}
        </PanelSectionRow>
      )}
      {showAction && (
        <>
          {profile && languages && (
            <>
              <WhenToTranslate config={config} change={change} />
              <PanelSectionRow>
                <Select
                  label="Translate from"
                  description={
                    inSteam && inSteam !== config.source
                      ? `In Steam this game is in ${languageName(inSteam)}.`
                      : undefined
                  }
                  selectedOption={config.source}
                  rgOptions={languageOptions(languages.sources)}
                  onChange={(choice) => change(pair(config, { source: choice.data }))}
                />
              </PanelSectionRow>
              <PanelSectionRow>
                <Select
                  label="Translate to"
                  selectedOption={config.target}
                  rgOptions={languageOptions(languages.targets)}
                  onChange={(choice) => change(pair(config, { target: choice.data }))}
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
              <ButtonItem
                layout="below"
                onClick={() => void controller.suspend(!session.suspended)}
              >
                {session.suspended ? "Turn reading on" : "Turn reading off"}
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
                    ? metered
                      ? "Send recognized text to Google Translate. API charges may apply."
                      : `Send the text of the game to Google. ${UNOFFICIAL}`
                    : "Translation · " +
                      (recipient(ai.translation) || "Unavailable") +
                      " · Context · " +
                      (recipient(ai.analysis) || "Unavailable") +
                      ". Text, terms and context may be sent to these services. API charges may apply." +
                      (google && !metered ? ` ${UNOFFICIAL}` : "")
                }
                disabled={draftArea}
                checked={consent}
                onChange={setConsent}
              />
            </PanelSectionRow>
          )}
          {!session.active && !!game.id && (
            <PanelSectionRow>
              <ToggleField
                label="Confirm offline play"
                description={
                  config.band === "custom" ? "Read the selected area" : "Read the entire screen"
                }
                disabled={!!blocked || !!catalog?.busy || !!missing.length}
                checked={offline}
                onChange={(offline) => change({ offline })}
              />
            </PanelSectionRow>
          )}
          {!session.active && session.message && (
            <PanelSectionRow>
              <div>Last session · {session.message}</div>
            </PanelSectionRow>
          )}
          <PanelSectionRow
            className={
              action.kind === "start" || action.kind === "stop" ? "ludo-action" : undefined
            }
            style={
              { "--action": action.kind === "stop" ? "#b83340" : "#0966ba" } as React.CSSProperties
            }
            onFocus={() => {
              actionFocused.current = true;
            }}
            onBlur={() => {
              actionFocused.current = false;
            }}
          >
            <ButtonItem
              layout="below"
              description={action.description}
              disabled={disabled}
              onClick={perform}
            >
              {action.label}
            </ButtonItem>
          </PanelSectionRow>
        </>
      )}

      {!session.active && error && game.id && (
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => {
              setConsent(false);
              reload();
            }}
          >
            Reload saved profile
          </ButtonItem>
        </PanelSectionRow>
      )}
      {!session.active && (
        <PanelSectionRow>
          <DialogButton ref={settingsButton} style={{ width: "100%" }} onClick={settings}>
            Settings
          </DialogButton>
        </PanelSectionRow>
      )}
      {(profile || session.active) && (
        <div style={{ fontSize: 14, color: muted, marginTop: 8 }}>
          <ShortcutHints config={config} />
        </div>
      )}
    </PanelSection>
  );
}
