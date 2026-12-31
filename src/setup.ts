import { useEffect, useState, useSyncExternalStore } from "react";
import { accounts } from "./accounts";
import {
  type AI,
  BALANCED,
  type Choice,
  changeProvider,
  choice,
  isGoogle,
  pace,
  providers,
} from "./ai";
import { useCatalog } from "./models";
import { useConnections, useProfile } from "./profile";
import type { Controller } from "./session";
import { currentGame } from "./steam";

const GAME_POLL_MS = 500;

/** The panel and the settings route can be mounted in different Steam windows. */
export function useSetup(controller: Controller, visible: boolean) {
  const [game, setGame] = useState(currentGame);
  useSyncExternalStore(controller.subscribe, controller.settingsSnapshot);
  const { catalog: known, failure, installer, follow } = useCatalog(controller, visible);
  const session = useSyncExternalStore(controller.subscribe, controller.snapshot);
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

  // A hidden view can still be reading the profile of the game before.
  const current = visible && (!!profile || !game.id);
  useEffect(() => {
    if (current) follow(config.source);
  }, [current, follow, config.source]);
  // Until the next reading, the catalog tells what the other language needs.
  const catalog = known?.source === config.source ? known : undefined;

  const { translation, analysis, unsaved } = useConnections(controller, profile);
  const opts = config.options ?? {};
  const translator = translation.provider === "local" ? choice("local", config.model) : translation;
  const google = isGoogle(translator.provider);
  const metered = translator.provider === "google";
  const remote = translator.provider !== "local";
  const canReadNotes = Object.keys(providers).includes(translator.provider) && !google;
  const canLink = canReadNotes && (remote || translator.model === "gemma4-e2b");
  const linked = canLink && opts.linked === true;
  const allowJoint = canReadNotes && (remote || translator.model !== "hy-mt3");
  const ai: AI = {
    translation: translator,
    ...(metered ? { googleLimit: opts.googleLimit ?? 10000 } : {}),
    linked,
    analysis: linked ? choice("joint") : analysis,
    consent: false,
    story: opts.story ?? ["context"],
    display: "replace",
    baseStyle: opts.baseStyle,
    timing: {
      ...pace(BALANCED, !remote),
      ...opts.timing,
    },
  };
  function updateRole(role: "translation" | "analysis", value: Choice) {
    if (!profile || currentGame().id !== profile.id || controller.snapshot().active) return;
    // Choosing another service must not erase the key already saved for it.
    const previous = ai[role];
    if (value.provider === previous.provider) {
      accounts.set(value, controller.settingsChanged);
      if (value.model === previous.model && value.effort === previous.effort) {
        controller.setConsent(false);
        controller.settingsChanged();
        return;
      }
    }
    const options = {
      ...opts,
      [role]: { provider: value.provider, model: value.model, effort: value.effort ?? "" },
    };
    if (role === "translation" && remote !== (value.provider !== "local") && ai.timing) {
      options.timing = changeProvider(ai.timing, remote);
    }
    if (
      opts.linked &&
      role === "translation" &&
      (isGoogle(value.provider) || (value.provider === "local" && value.model !== "gemma4-e2b"))
    )
      options.linked = false;
    change({
      options,
      ...(role === "translation" && value.provider === "local" ? { model: value.model } : {}),
    });
  }

  const required = new Set(
    [ai.translation, ai.analysis].filter((c) => c.provider === "local").map((c) => c.model),
  );
  if (!required.size) required.add("ocr-only");

  function reload() {
    if (!game.id) return;
    controller.drafts.delete(game.id);
    controller.unsaved.delete(game.id);
    controller.profileRevision++;
    controller.settingsChanged();
  }
  return {
    game,
    config,
    profile,
    session,
    catalog,
    languages: known,
    failure,
    installer,
    error,
    reload,
    savedRules,
    change,
    ai,
    canLink,
    allowJoint,
    updateRole,
    required,
    unsaved,
    options: { ai, change: (patch: Partial<AI>) => change({ options: { ...opts, ...patch } }) },
    warning:
      game.id && controller.unsaved.has(game.id)
        ? "Could not save the last change. It lasts until Steam restarts."
        : "",
  };
}

export type Setup = ReturnType<typeof useSetup>;
