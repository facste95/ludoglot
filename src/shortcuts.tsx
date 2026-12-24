import { ButtonItem, DropdownItem, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import {
  binding,
  buttons,
  conflict,
  padCodes,
  SHORTCUTS,
  type Shortcut,
  type ShortcutAction,
} from "./display";
import { rpc } from "./rpc";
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
  return [...presets, { data: value, label }];
}

const labels: Record<ShortcutAction, string> = {
  shortcut: "Translate",
  pauseShortcut: "Hide/show",
  sessionShortcut: "Open/stop",
};
const invalid = "Use 1 to 4 buttons. Leave Steam and Quick Access free.";

function record(native: boolean, finish: (value?: Shortcut, error?: string) => void) {
  let index: number | undefined;
  const keys = new Set<number>();
  let done = false;
  const end = (value?: Shortcut, error?: string) => {
    if (done) return;
    done = true;
    finish(value, error);
  };
  let listener: { unregister(): void } | undefined;
  try {
    if (!native)
      listener = SteamClient.Input?.RegisterForControllerInputMessages?.((id, key, down) => {
        if (key === 34 || key === 46) return end(undefined, invalid);
        if (!buttons[key] || (index !== undefined && index !== id)) return;
        if (down) {
          index = id;
          keys.add(key);
          if (keys.size > 4) end(undefined, invalid);
        } else if (keys.has(key)) end([...keys]);
      });
  } catch (error) {
    report("controller", error);
  }
  // Choose one input source per binding so a pad cannot fire the same action twice.
  let polling = native;
  if (native)
    void rpc("record_shortcut", "begin")
      .then(() => {
        polling = false;
      })
      .catch(() => end(undefined, "Could not record this shortcut."));
  const poll = native
    ? setInterval(() => {
        if (done || polling) return;
        polling = true;
        void rpc("record_shortcut", "poll")
          .then((value) => {
            polling = false;
            if (done || !value) return;
            if (value.length) end({ device: "evdev", keys: value });
            else end(undefined, invalid);
          })
          .catch(() => end(undefined, "Could not record this shortcut."));
      }, 100)
    : undefined;
  const timer = setTimeout(() => end(undefined, "No shortcut recorded."), 10000);
  return () => {
    done = true;
    clearTimeout(timer);
    clearInterval(poll);
    try {
      listener?.unregister();
    } catch (error) {
      report("shortcut", error);
    }
    if (native)
      void rpc("record_shortcut", "end").catch(() => {
        // rpc reports disconnects. The backend expires the recording independently.
      });
  };
}

export function Shortcuts({
  config,
  change,
}: {
  config: Settings;
  change: (patch: Partial<Settings>) => void;
}) {
  const [devices, setDevices] = useState<string[]>();
  const [recording, setRecording] = useState<{ action: ShortcutAction; native: boolean }>();
  const [message, setMessage] = useState("");
  useEffect(() => {
    let mounted = true;
    const scan = () =>
      void rpc("input_devices")
        .then((names) => {
          if (mounted) setDevices(names);
        })
        .catch(() => {
          if (mounted) setDevices([]);
        });
    scan();
    const timer = setInterval(scan, 5000);
    return () => {
      mounted = false;
      clearInterval(timer);
    };
  }, []);
  function choose(action: ShortcutAction, value: Shortcut, native = false) {
    const keys = native && typeof value === "object" && !Array.isArray(value) ? value.keys : [];
    const patch = native
      ? { deviceKeys: { ...config.deviceKeys, [action]: keys } }
      : { [action]: value };
    const other = conflict({ ...config, ...patch }, action, native);
    if (other) {
      setMessage(`Too similar to the combination of “${labels[other]}”.`);
      return;
    }
    setMessage("");
    change(patch);
  }
  function forget(action: ShortcutAction) {
    const { [action]: _, ...deviceKeys } = config.deviceKeys ?? {};
    setMessage("");
    change({ deviceKeys });
  }
  const latest = useRef(choose);
  latest.current = choose;
  const available = !!devices?.length;
  useEffect(() => {
    if (!recording) return;
    return record(recording.native, (value, error) => {
      setRecording(undefined);
      if (value) latest.current(recording.action, value, recording.native);
      else setMessage(error ?? invalid);
    });
  }, [recording]);
  function field(action: ShortcutAction) {
    const value = binding(config, action);
    const keys = config.deviceKeys?.[action];
    return (
      <Row key={action}>
        {recording?.action === action ? (
          <ButtonItem
            layout="below"
            description="Press 1 to 4 buttons, then release"
            onClick={() => setRecording(undefined)}
          >
            Cancel
          </ButtonItem>
        ) : (
          <DropdownItem
            label={labels[action]}
            selectedOption={value}
            disabled={!!recording}
            description={keys ? `Also ${deviceLabel(keys)} during play` : undefined}
            rgOptions={[
              ...options(value),
              { data: "record", label: "Record buttons…" },
              ...(available ? [{ data: "device", label: "Record keyboard or mouse…" }] : []),
              ...(keys ? [{ data: "remove", label: `Remove ${deviceLabel(keys)}` }] : []),
            ]}
            onChange={({ data }) => {
              if (data === "remove") return forget(action);
              if (data === "record" || data === "device") {
                setMessage("");
                setRecording({ action, native: data === "device" });
              } else choose(action, data);
            }}
          />
        )}
      </Row>
    );
  }
  return (
    <>
      {config.manual && field("shortcut")}
      {field("pauseShortcut")}
      {field("sessionShortcut")}
      {message && (
        <Row>
          <div role="status">{message}</div>
        </Row>
      )}
      <Row>
        <div style={{ fontSize: 13 }}>
          Choose buttons unused by the game. Open/stop opens Decky before play and stops a running
          session.
        </div>
      </Row>
    </>
  );
}
