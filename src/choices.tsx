import { DialogButton, Focusable } from "@decky/ui";
import { useLayoutEffect, useRef, useState } from "react";
import { accounts } from "./accounts";
import { size, small } from "./action";
import { type Choice, choice, connectionOk, isGoogle, providers } from "./ai";
import { languageName } from "./languages";
import { type Catalog, names } from "./models";
import type { Setup } from "./setup";
import { accents, Card, Chip, choiceStyle, Icon, muted } from "./theme";

const general = "A general model that can follow the story.";
const program = "Uses the program and the account you already have.";
const notes: Record<string, string> = {
  "hy-mt3": "Built for translation and tested on a Steam Deck.",
  qwen3: "The smallest download that can follow the story.",
  "qwen3-1.7b": "A larger Qwen3 that can follow the story.",
  "qwen3-4b": "The largest Qwen3 needs more memory.",
  "gemma4-e2b": "This experimental model translates and follows the story in one request.",
  "google-free": "This unofficial service needs no key or account and may refuse requests or stop.",
  google: "Google Cloud Translation charges by character.",
  gemini: general,
  claude: general,
  openai: general,
  compatible: "Your own server, such as Ollama.",
  codex: program,
  "claude-code": program,
  joint: "The translation model also follows the story.",
  off: "Dialogue is translated without notes.",
};

const roles = { translation: "Translation", analysis: "Context" };
type Role = keyof typeof roles;
const idOf = (value: Choice) => (value.provider === "local" ? value.model : value.provider);

function choices(catalog: Catalog, role: Role, allowJoint: boolean) {
  const context = role === "analysis";
  const local = Object.keys(catalog.models).filter(
    (id) => names[id] && (!context || id !== "hy-mt3"),
  );
  return [
    { heading: "", ids: context ? (allowJoint ? ["off", "joint"] : ["off"]) : [] },
    { heading: providers.local, ids: local },
    { heading: "Online, free", ids: context ? [] : ["google-free"] },
    {
      heading: "Online, with your key",
      ids: [...(context ? [] : ["google"]), "gemini", "claude", "openai", "compatible"],
    },
    { heading: "Online, with your account", ids: ["codex", "claude-code"] },
  ].filter((group) => group.ids.length);
}

function initial(id: string) {
  if (names[id]) return choice("local", id);
  if (isGoogle(id)) return choice(id, "nmt");
  return choice(id, id === "codex" ? "gpt-6.3-astra" : id === "claude-code" ? "sonnet" : "");
}

function labels(catalog: Catalog, id: string) {
  const item = catalog.models[id];
  if (item)
    return [
      "Offline",
      ...(id === "hy-mt3" ? ["Recommended"] : []),
      item.installed ? "Installed" : size(item.size),
      ...(catalog.busy === id ? [`${Math.floor(catalog.progress * 100)}%`] : []),
    ];
  if (id === "off" || id === "joint") return [];
  if (id === "google-free") return ["Online", "Free"];
  if (id === "codex" || id === "claude-code") return ["Online", "Your account"];
  const account = accounts.fill(choice(id));
  const missing =
    id === "compatible" ? !account.base && "Address missing" : !account.token && "Key missing";
  return ["Online", "Your key", ...(accounts.loaded && missing ? [missing] : [])];
}

function state(value: Choice, catalog: Catalog): string {
  const { provider, model } = value;
  if (provider === "off") return "Off";
  if (provider === "joint") return "Ready";
  if (provider === "local") {
    const item = catalog.models[model];
    if (item?.installed) return "Ready";
    return small(item, languageName(catalog.source))?.state ?? "Not installed";
  }
  if (!connectionOk(value)) {
    if (!accounts.loaded) return "Check settings";
    return provider === "compatible"
      ? value.base
        ? "Check address"
        : "Address missing"
      : "Key missing";
  }
  return model.trim() ? "Ready" : "Choose model";
}
/** "OpenAI-compatible" is OC and "Qwen3 1.7B" is QW, because the maker is often the same. */
function initials(name: string) {
  const [first, second = ""] = name.split(/[\s·-]+/).filter(Boolean);
  return (/^[a-z]/i.test(second) ? first[0] + second[0] : first.slice(0, 2)).toUpperCase();
}
function Tile({ children, color }: { children: React.ReactNode; color: string }) {
  return (
    <span
      aria-hidden="true"
      style={{
        order: -1,
        display: "grid",
        placeItems: "center",
        width: "2.4em",
        height: "2.4em",
        borderRadius: 8,
        background: color,
        color: "#111720",
        fontWeight: 700,
        flex: "none",
      }}
    >
      {children}
    </span>
  );
}
function capabilities(id: string) {
  if (id === "off" || id === "joint") return [];
  return id === "hy-mt3" || isGoogle(id) ? ["Translates"] : ["Translates", "Follows the story"];
}
type Props = Pick<Setup, "ai" | "allowJoint" | "updateRole"> & {
  catalog: Catalog;
  children: React.ReactNode;
};
export function ModelChoices({ ai, allowJoint, updateRole, catalog, children }: Props) {
  const [role, open] = useState<Role>();
  const root = useRef<HTMLDivElement>(null);
  const last = useRef<Role>(undefined);
  useLayoutEffect(() => {
    const list = root.current;
    if (role) {
      (
        list?.querySelector<HTMLElement>("[aria-selected=true]") ??
        list?.querySelector<HTMLElement>("[role=option]")
      )?.focus();
      last.current = role;
    } else if (last.current) {
      // The list can be many screens tall. Restore both rows together before the next paint.
      list
        ?.querySelector<HTMLElement>(`[data-role=${last.current}] [aria-haspopup]`)
        ?.focus({ preventScroll: true });
      list
        ?.querySelector<HTMLElement>("[data-role=translation]")
        ?.scrollIntoView?.({ block: "nearest" });
    }
  }, [role]);

  function row(key: Role) {
    const current = idOf(ai[key]);
    const available = choices(catalog, key, allowJoint).some((g) => g.ids.includes(current));
    const status = available ? state(ai[key], catalog) : "Unavailable";
    const color = status === "Ready" ? accents.Words : status === "Off" ? muted : accents.Look;
    return (
      <fieldset
        style={{ margin: 0, padding: 0, border: 0, minWidth: 0, scrollMarginTop: 120 }}
        data-role={key}
        aria-label={roles[key]}
      >
        <DialogButton
          {...{ "aria-haspopup": "listbox" }}
          style={choiceStyle}
          onClick={() => open(key)}
        >
          <Tile color={key === "translation" ? accents.Model : accents.Keys}>
            <Icon
              path={key === "analysis" ? "M3 4h18v13H10l-6 4v-4H3z M7 9h10 M7 13h6" : undefined}
            />
          </Tile>
          <span style={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>
            <small style={{ display: "block" }}>{roles[key]}</small>
            <strong style={{ fontSize: "1.15em" }}>
              {current === "off"
                ? "No notes"
                : available
                  ? (names[current] ?? providers[current])
                  : "Choose another"}
            </strong>
          </span>
          <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.9em" }}>
            <span
              style={{
                background: color,
                width: 10,
                height: 10,
                borderRadius: "50%",
                boxShadow: "0 0 0 1px #23262e",
              }}
            />
            {status}
          </span>
          <Icon path="M9 5l7 7-7 7" />
        </DialogButton>
      </fieldset>
    );
  }

  return (
    <div ref={root}>
      {role ? (
        <Focusable
          role="listbox"
          aria-label={roles[role]}
          flow-children="vertical"
          onCancelActionDescription="Back"
          onCancelButton={(event) => {
            event.stopPropagation();
            open(undefined);
          }}
        >
          {choices(catalog, role, allowJoint).map(({ heading, ids }) => (
            <div key={heading} style={{ display: "grid", gap: 12 }}>
              {heading && (
                <strong style={{ margin: "16px 0 6px", color: accents.Model }}>{heading}</strong>
              )}
              {ids.map((id) => {
                const selected = idOf(ai[role]) === id;
                return (
                  <DialogButton
                    key={id}
                    {...{ role: "option", "aria-selected": selected }}
                    preferredFocus={selected}
                    onClick={() => {
                      if (!selected) updateRole(role, initial(id));
                      open(undefined);
                    }}
                    style={{
                      ...choiceStyle,
                      border: id === "hy-mt3" ? "2px solid #ffcf64" : "2px solid transparent",
                      boxShadow: selected ? `inset 3px 0 ${accents.Model}` : undefined,
                    }}
                  >
                    <span style={{ flex: 1, minWidth: 0 }}>
                      <strong>
                        {id === "gemma4-e2b" ? "Gemma 4 E2B" : (names[id] ?? providers[id])}
                      </strong>
                      {selected && <strong aria-hidden="true"> ✓</strong>}
                      <span style={{ display: "block", fontSize: "0.92em", fontWeight: 400 }}>
                        {notes[id]}
                      </span>
                      <span style={{ display: "flex", gap: 5, flexWrap: "wrap", marginTop: 5 }}>
                        {[...labels(catalog, id), ...capabilities(id)].map((label) => (
                          <Chip key={label} label={label} />
                        ))}
                      </span>
                    </span>
                    <Tile color={names[id] ? accents.Reading : accents.Model}>
                      {initials(names[id] ?? providers[id])}
                    </Tile>
                  </DialogButton>
                );
              })}
            </div>
          ))}
        </Focusable>
      ) : (
        <>
          <Card title="Active models">
            <div style={{ display: "grid", gap: 8 }}>
              {row("translation")}
              {!ai.linked && row("analysis")}
            </div>
          </Card>
          {children}
        </>
      )}
    </div>
  );
}
