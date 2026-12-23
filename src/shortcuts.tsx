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
  shortcut: "Shortcut",
  pauseShortcut: "Hide shortcut",
  sessionShortcut: "Open or stop shortcut",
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
  const [controllers, setControllers] = useState<string[]>([]);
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
    let list: { unregister(): void } | undefined;
    try {
      list = SteamClient.Input?.RegisterForControllerListChanges?.((pads) =>
        setControllers(pads.map((p) => p.strName)),
      );
    } catch (error) {
      report("controller list", error);
    }
    return () => {
      mounted = false;
      clearInterval(timer);
      list?.unregister();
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
  function field(action: ShortcutAction, description?: string) {
    const value = binding(config, action);
    const keys = config.deviceKeys?.[action];
    return (
      <div key={action}>
        <Row>
          <DropdownItem
            label={labels[action]}
            description={description}
            selectedOption={value}
            rgOptions={options(value)}
            disabled={!!recording}
            onChange={({ data }) => choose(action, data)}
          />
        </Row>
        <Row>
          <ButtonItem
            layout="below"
            disabled={!!recording && action !== recording?.action}
            description={
              action === recording?.action
                ? "Press 1 to 4 buttons together, then release."
                : undefined
            }
            onClick={() => {
              setMessage("");
              setRecording(recording ? undefined : { action, native: false });
            }}
          >
            {action === recording?.action ? "Cancel recording" : "Record shortcut"}
          </ButtonItem>
        </Row>
        {keys && !recording && (
          <Row>
            <ButtonItem
              layout="below"
              description={`Also ${deviceLabel(keys)}, during a session.`}
              onClick={() => forget(action)}
            >
              Remove device combination
            </ButtonItem>
          </Row>
        )}
        {available && !keys && !recording && (
          <Row>
            <ButtonItem
              layout="below"
              description="Add a keyboard, mouse or a pad Steam misses in games."
              onClick={() => {
                setMessage("");
                setRecording({ action, native: true });
              }}
            >
              Record on device
            </ButtonItem>
          </Row>
        )}
      </div>
    );
  }
  return (
    <>
      {config.manual && field("shortcut")}
      {field("pauseShortcut")}
      {field("sessionShortcut", "Stops the session. Before it, opens Decky to confirm and start.")}
      {message && (
        <Row>
          <div role="status">{message}</div>
        </Row>
      )}
      {controllers.length > 0 && (
        <Row>
          <div>{controllers.join(" · ")}</div>
        </Row>
      )}
      {devices && (
        <Row>
          <div>{available ? devices.join(" · ") : "Extra input devices unavailable."}</div>
        </Row>
      )}
    </>
  );
}
