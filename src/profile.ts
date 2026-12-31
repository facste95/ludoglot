import { useEffect, useState } from "react";
import { accounts } from "./accounts";
import { choice } from "./ai";
import { overlayPosition } from "./display";
import type { Rules } from "./preferences";
import { rpc } from "./rpc";
import type { Controller, Settings } from "./session";
import { currentGame } from "./steam";

type Profile = {
  revision: number;
  id: number;
  settings: Settings;
  /** Missing while the ones of another language or glossary are being read. */
  rules?: Rules;
  automatic?: string[];
};

/** Every change is used at once and saved at once. "No profile" leaves nothing on the disk. */
export async function keep(controller: Controller, id: number, settings: Settings) {
  controller.drafts.set(id, settings);
  controller.unsaved.delete(id);
  controller.settingsChanged();
  if (settings.glossary === 0) return;
  const saved = await rpc("save_profile", id, settings).catch(() => false);
  // A later change has its own answer.
  if (!saved && controller.drafts.get(id) === settings) {
    controller.unsaved.add(id);
    controller.settingsChanged();
  }
}

/** The saved settings and rules of a game, with the changes not started yet. */
export function useProfile(controller: Controller, id: number | null, enabled: boolean) {
  const [result, setLoaded] = useState<Profile>();
  const [error, setError] = useState("");
  const [attempt, retryRead] = useState(0);
  const revision = controller.profileRevision;
  const loaded = result?.revision === revision ? result : undefined;
  function retry() {
    setLoaded(undefined);
    retryRead((n) => n + 1);
  }
  const draft = id ? controller.drafts.get(id) : undefined;
  const settings = draft ?? loaded?.settings;
  // The other view can change language while this one is still mounted.
  const sameRules =
    loaded?.settings.source === settings?.source &&
    loaded?.settings.target === settings?.target &&
    loaded?.settings.glossary === settings?.glossary;
  const profile =
    enabled && loaded?.id === id && settings
      ? { ...loaded, settings, rules: sameRules ? loaded.rules : undefined }
      : undefined;
  useEffect(() => {
    setError("");
    if (!enabled || !id) return setLoaded(undefined);

    // A first draft does not need another read if it kept the same rules.
    if (loaded?.id === id && sameRules) return;
    let stale = false;
    const fail = (message: string) => {
      setLoaded(undefined);
      setError(message);
    };
    void Promise.all([
      controller.available(),
      rpc("profile", id, draft?.target ?? "", draft?.glossary ?? null, draft?.source ?? ""),
    ])
      .then(([available, next]) => {
        if (stale) return;
        if (!available || !next?.settings) {
          return fail(available ? "Profile unavailable." : "Local service unavailable.");
        }
        const saved = draft ?? next.settings;
        const settings: Settings = {
          ...saved,
          band: saved.band === "custom" ? "custom" : "whole",
        };
        const position = overlayPosition(settings.band, settings.position);
        setLoaded({
          revision,
          id,
          settings: { ...settings, position },
          rules: next.rules,
          automatic: next.automatic,
        });
      })
      .catch(() => {
        if (!stale) fail("Profile unavailable.");
      });
    return () => {
      stale = true;
    };
  }, [controller, id, enabled, revision, attempt, draft?.source, draft?.target, draft?.glossary]);
  function change(next: Partial<Settings>) {
    if (revision !== controller.profileRevision) return;
    if (!id || !profile || controller.snapshot().active || currentGame().id !== id) return;
    if (next.offline === undefined) controller.setConsent(false);
    const current = controller.drafts.get(id) ?? profile.settings;
    const value = { ...current, ...next };
    value.position = overlayPosition(value.band, value.position);
    if (JSON.stringify(value) !== JSON.stringify(current)) void keep(controller, id, value);
  }
  return {
    savedRules(rules: Rules, automatic: string[]) {
      setLoaded((old) =>
        old?.revision === revision &&
        old.id === id &&
        old?.settings.source === profile?.settings.source &&
        old?.settings.target === profile?.settings.target &&
        old?.settings.glossary === profile?.settings.glossary
          ? { ...old, rules, automatic }
          : old,
      );
    },
    config: profile?.settings ?? controller.settings,
    profile,
    error,
    change,
    retry,
  };
}

/** The services of each role. Their keys are in the accounts, so a profile never has them. */
export function useConnections(controller: Controller, profile?: Profile) {
  useEffect(() => {
    void accounts.load().then(controller.settingsChanged);
  }, [controller, profile?.id]);
  const role = (key: "translation" | "analysis", fallback: string) => {
    const v = profile?.settings.options?.[key];
    return v
      ? accounts.fill({ ...choice(v.provider, v.model), effort: v.effort })
      : choice(fallback);
  };
  return {
    translation: role("translation", "local"),
    analysis: role("analysis", "off"),
    unsaved: accounts.unsaved,
  };
}
