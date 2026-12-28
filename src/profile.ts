import { useEffect, useState } from "react";
import { accounts } from "./accounts";
import { type Choice, choice } from "./ai";
import { overlayPosition } from "./display";
import type { Rules } from "./preferences";
import { rpc } from "./rpc";
import type { Controller, Settings } from "./session";
import { currentGame } from "./steam";

type Profile = {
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
  if (settings.glossary === 0) return;
  const saved = await rpc("save_profile", id, settings).catch(() => false);
  // A later change has its own answer.
  if (!saved && controller.drafts.get(id) === settings) controller.unsaved.add(id);
}

/** The saved settings and rules of a game, with the changes not started yet. */
export function useProfile(controller: Controller, id: number | null, enabled: boolean) {
  const [loaded, setLoaded] = useState<Profile>();
  const [error, setError] = useState("");
  const [revision, reload] = useState(0);
  const [, redraw] = useState(0);
  const retry = () => reload((n) => n + 1);
  // A single snapshot owns the settings and rules. Never combine different games or languages.
  const profile =
    enabled && loaded?.id === id
      ? { ...loaded, settings: controller.drafts.get(loaded.id) ?? loaded.settings }
      : undefined;
  useEffect(() => {
    setError("");
    if (!enabled || !id) return setLoaded(undefined);
    const draft = controller.drafts.get(id);
    let stale = false;
    const fail = (message: string) => {
      setLoaded(undefined);
      setError(message);
    };
    void Promise.all([
      controller.available(),
      rpc("profile", id, draft?.target ?? "", draft?.glossary),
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
  }, [controller, id, enabled, revision]);
  function change(next: Partial<Settings>) {
    if (!id || !profile || currentGame().id !== id) return;
    const value = { ...profile.settings, ...next };
    value.position = overlayPosition(value.band, value.position);
    // The key of a service is not in the profile, so typing it changes nothing here.
    if (JSON.stringify(value) === JSON.stringify(profile.settings)) return;
    void keep(controller, id, value).then(() => redraw((n) => n + 1));
    const { target, glossary } = profile.settings;
    if (value.target === target && value.glossary === glossary)
      setLoaded((old) => (old?.id === id ? { ...old, settings: value } : old));
    else {
      // The panel stays as it is. Only the rules belong to the language and to the glossary.
      setLoaded({ id, settings: value });
      retry();
    }
  }
  return {
    savedRules(rules: Rules, automatic: string[]) {
      setLoaded((old) =>
        old?.id === id &&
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
  const [, redraw] = useState(0);
  const refresh = () => redraw((n) => n + 1);
  useEffect(() => {
    void accounts.load().then(() => redraw((n) => n + 1));
  }, [profile?.id]);
  const saved = profile?.settings.options;
  const role = (key: "translation" | "analysis", fallback: string) => {
    const v = saved?.[key];
    return v ? { ...choice(v.provider, v.model), effort: v.effort } : choice(fallback);
  };
  const roles =
    profile && controller.gameKey === profile.id && controller.connections
      ? controller.connections
      : {
          translation: role("translation", "local"),
          analysis: role("analysis", "off"),
        };
  function update(key: "translation" | "analysis", value: Choice) {
    if (!profile) return;
    // A new service arrives without a key: it must not erase the saved one.
    if (value.provider === roles[key].provider) accounts.set(value, refresh);
    controller.connections = { ...roles, [key]: { ...value, token: "", base: "" } };
    controller.gameKey = profile.id;
    refresh();
  }
  return {
    translation: accounts.fill(roles.translation),
    analysis: accounts.fill(roles.analysis),
    unsaved: accounts.unsaved,
    update,
  };
}
