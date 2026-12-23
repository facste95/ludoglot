import { ButtonItem, DropdownItem, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import { buttons, padCodes, pauseBinding, sameShortcut, SHORTCUTS, type Shortcut } from "./display";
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

function options(value: Shortcut) {
  const presets = SHORTCUTS.map(({ data, label }) => ({ data, label }));
  if (typeof value === "string") return presets;
  const label = Array.isArray(value)
    ? value.map((key) => buttons[key]).join(" + ") || "None"
    : `${value.keys.map((k) => keyNames[k] ?? `Key ${k}`).join(" + ")} · Device`;
  return [...presets, { data: value, label }];
}

type Action = "shortcut" | "pauseShortcut";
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
  const [recording, setRecording] = useState<{ action: Action; native: boolean }>();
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
  const translate = config.shortcut ?? "upper";
  const pause = pauseBinding(config);
  function choose(action: Action, value: Shortcut) {
    const patch = { [action]: value };
    const next = { ...config, ...patch };
    if (sameShortcut(next.shortcut ?? "upper", pauseBinding(next))) {
      setMessage("Choose different shortcuts.");
      return;
    }
    setMessage("");
    change(patch);
  }
  const latest = useRef(choose);
  latest.current = choose;
  const available = !!devices?.length;
  useEffect(() => {
    if (!recording) return;
    return record(recording.native, (value, error) => {
      setRecording(undefined);
      if (value) latest.current(recording.action, value);
      else setMessage(error ?? invalid);
    });
  }, [recording]);
  function field(action: Action, value: Shortcut, label: string) {
    return (
      <div key={action}>
        <Row>
          <DropdownItem
            label={label}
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
        {available && !recording && (
          <Row>
            <ButtonItem
              layout="below"
              description="Use a keyboard, mouse or a pad Steam misses in games."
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
      {config.manual && field("shortcut", translate, "Shortcut")}
      {field("pauseShortcut", pause, "Hide shortcut")}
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
