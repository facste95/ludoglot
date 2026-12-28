import { Focusable, type GamepadEvent, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import {
  binding,
  buttons,
  conflict,
  padButtons,
  padCodes,
  SHORTCUTS,
  type Shortcut,
  type ShortcutAction,
  sameButtons,
} from "./display";
import { rpc } from "./rpc";
import { Select } from "./select";
import { report, type Settings } from "./session";

const keyNames: Record<number, string> = {
  1: "Esc",
  12: "-",
  13: "=",
  14: "Backspace",
  15: "Tab",
  26: "[",
  27: "]",
  28: "Enter",
  29: "Ctrl",
  39: ";",
  40: "'",
  41: "`",
  42: "Shift",
  43: "\\",
  51: ",",
  52: ".",
  53: "/",
  54: "Right Shift",
  56: "Alt",
  57: "Space",
  58: "Caps Lock",
  87: "F11",
  88: "F12",
  97: "Right Ctrl",
  100: "Right Alt",
  102: "Home",
  103: "Up",
  104: "Page up",
  105: "Left",
  106: "Right",
  107: "End",
  108: "Down",
  109: "Page down",
  110: "Insert",
  111: "Delete",
  125: "Left Meta",
  126: "Right Meta",
  272: "Mouse left",
  273: "Mouse right",
  274: "Mouse middle",
  275: "Mouse back",
  276: "Mouse forward",
};
for (const [button, code] of Object.entries(padCodes)) keyNames[code] = buttons[Number(button)];
for (const [offset, row] of [
  [2, "1234567890"],
  [16, "QWERTYUIOP"],
  [30, "ASDFGHJKL"],
  [44, "ZXCVBNM"],
] as const)
  Array.from(row).forEach((letter, i) => {
    keyNames[offset + i] = letter;
  });
for (let i = 0; i < 10; i++) keyNames[59 + i] = `F${i + 1}`;

function deviceLabel(keys: number[]) {
  return keys.map((k) => keyNames[k] ?? `Key ${k}`).join(" + ");
}

function options(value: Shortcut) {
  const presets = SHORTCUTS.map(({ data, label }) => ({ data, label }));
  if (typeof value === "string") return presets;
  const label = Array.isArray(value)
    ? value.map((key) => buttons[key]).join(" + ") || "None"
    : `${deviceLabel(value.keys)} · Device`;
  // A recording can be the same as a preset.
  return [{ data: value, label }, ...presets.filter(({ data }) => !sameButtons(data, value))];
}

const labels: Record<ShortcutAction, string> = {
  shortcut: "Translate",
  pauseShortcut: "Hide/show",
  sessionShortcut: "Open/stop",
};
const invalid = "Use 1 to 4 buttons. Leave Steam and Quick Access free.";
const RECORD_MS = 10_000;
const POLL_MS = 100;
/** Steam can miss the back buttons. The reading of the plugin, the one used in the game, goes first. */
const STEAM_DELAY_MS = 3 * POLL_MS;

/** Waits for one combination, from Steam or from any device the plugin can read. */
function record(finish: (value?: Shortcut, error?: string) => void) {
  const keys = new Set<number>();
  let pad: number | undefined;
  let done = false;
  let late: ReturnType<typeof setTimeout> | undefined;
  const end = (value?: Shortcut, error?: string) => {
    if (done) return;
    done = true;
    finish(value, error);
  };
  let listener: { unregister(): void } | undefined;
  try {
    listener = SteamClient.Input?.RegisterForControllerInputMessages?.((id, key, down) => {
      if (key === 34 || key === 46) return end(undefined, invalid);
      if (late || !buttons[key] || (pad !== undefined && pad !== id)) return;
      if (down) {
        pad = id;
        keys.add(key);
        if (keys.size > 4) end(undefined, invalid);
      } else if (keys.has(key)) late = setTimeout(() => end([...keys]), STEAM_DELAY_MS);
    });
  } catch (error) {
    report("controller", error);
  }
  let asking = true;
  const ask = (action: "begin" | "poll") => {
    asking = true;
    void rpc("record_shortcut", action)
      .then((codes) => {
        asking = false;
        if (!codes) return;
        const known = padButtons(codes);
        if (!codes.length) end(undefined, invalid);
        else end(known ?? { device: "evdev", keys: codes });
      })
      // Without the plugin, Steam can still answer.
      .catch(() => {});
  };
  ask("begin");
  const poll = setInterval(() => {
    if (!done && !asking) ask("poll");
  }, POLL_MS);
  const timer = setTimeout(() => end(undefined, "No button arrived. Try again."), RECORD_MS);
  return () => {
    done = true;
    clearTimeout(timer);
    clearTimeout(late);
    clearInterval(poll);
    try {
      listener?.unregister();
    } catch (error) {
      report("shortcut", error);
    }
    void rpc("record_shortcut", "end").catch(() => {
      // rpc reports disconnects. The backend expires the recording independently.
    });
  };
}

/** While it has the focus, the buttons are only recorded: they do not move or close the panel. */
function Recorder({ label, cancel }: { label: string; cancel: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => box.current?.focus(), []);
  const swallow = (e: GamepadEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };
  return (
    <Focusable
      ref={box}
      preferredFocus
      noFocusRing
      tabIndex={0}
      onButtonDown={swallow}
      onButtonUp={swallow}
      style={{
        display: "grid",
        gap: 8,
        margin: "6px 0",
        padding: 12,
        borderRadius: 6,
        color: "white",
        background: "#79ddff1f",
        boxShadow: "inset 0 0 0 2px #79ddff",
      }}
    >
      <strong>{label}</strong>
      <span role="status" style={{ fontSize: 13 }}>
        Press 1 to 4 buttons together, then release them.
      </span>
      <button
        type="button"
        tabIndex={-1}
        onClick={cancel}
        style={{
          background: "#30465b",
          color: "white",
          border: 0,
          borderRadius: 3,
          fontSize: 13,
          minHeight: 34,
        }}
      >
        Cancel
      </button>
    </Focusable>
  );
}

export function Shortcuts({
  config,
  change,
}: {
  config: Settings;
  change: (patch: Partial<Settings>) => void;
}) {
  const [recording, setRecording] = useState<ShortcutAction>();
  const [message, setMessage] = useState<{ action: ShortcutAction; text: string }>();
  const rows = useRef<HTMLDivElement>(null);
  function choose(action: ShortcutAction, value: Shortcut) {
    // A keyboard or a mouse is added to the buttons of the pad.
    const device = typeof value === "object" && !Array.isArray(value);
    const patch = device
      ? { deviceKeys: { ...config.deviceKeys, [action]: value.keys } }
      : { [action]: value };
    const other = conflict({ ...config, ...patch }, action, device);
    if (other) {
      setMessage({ action, text: `“${labels[other]}” already uses these buttons.` });
      return;
    }
    setMessage(undefined);
    change(patch);
  }
  function forget(action: ShortcutAction) {
    const { [action]: _, ...deviceKeys } = config.deviceKeys ?? {};
    setMessage(undefined);
    change({ deviceKeys });
  }
  const latest = useRef(choose);
  latest.current = choose;
  useEffect(() => {
    if (!recording) return;
    const stop = record((value, error) => {
      setRecording(undefined);
      if (value) latest.current(recording, value);
      else setMessage({ action: recording, text: error ?? invalid });
    });
    return () => {
      stop();
      // The box had the focus: give it back to the row that it replaced.
      setTimeout(() =>
        rows.current
          ?.querySelector<HTMLElement>(`[data-action=${recording}] [aria-haspopup]`)
          ?.focus(),
      );
    };
  }, [recording]);
  function field(action: ShortcutAction) {
    const value = binding(config, action);
    const keys = config.deviceKeys?.[action];
    return (
      <Row key={action}>
        <div data-action={action}>
          {recording === action ? (
            <Recorder label={labels[action]} cancel={() => setRecording(undefined)} />
          ) : (
            <Select<Shortcut | "record" | "remove">
              label={labels[action]}
              selectedOption={value}
              disabled={!!recording}
              description={keys ? `Also ${deviceLabel(keys)} during play` : undefined}
              rgOptions={[
                { data: "record", label: "Record buttons…" },
                ...options(value),
                ...(keys
                  ? [{ data: "remove" as const, label: `Remove ${deviceLabel(keys)}` }]
                  : []),
              ]}
              onChange={({ data }) => {
                if (data === "remove") return forget(action);
                if (data !== "record") return choose(action, data);
                setMessage(undefined);
                setRecording(action);
              }}
            />
          )}
          {message?.action === action && (
            <div role="status" style={{ fontSize: 13, padding: "4px 0 10px", color: "#ffc651" }}>
              {message.text}
            </div>
          )}
        </div>
      </Row>
    );
  }
  return (
    <div ref={rows}>
      {config.manual && field("shortcut")}
      {field("pauseShortcut")}
      {field("sessionShortcut")}
      <Row>
        <div style={{ fontSize: 13 }}>
          Choose buttons unused by the game. A keyboard or a mouse works too. If a combination
          contains another one, the shorter one answers when you release it. Open/stop opens Decky
          before play and stops a running session.
        </div>
      </Row>
    </div>
  );
}
