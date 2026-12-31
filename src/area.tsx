import { ButtonItem, DialogButton, Focusable, PanelSectionRow, ToggleField } from "@decky/ui";
import { type Settings, START_DELAY } from "./session";
import { accents, Card, choiceStyle, Icon, muted } from "./theme";

type Controls = {
  config: Settings;
  change: (next: Partial<Settings>) => void;
};

export function AreaSettings({ edit, config, change }: Controls & { edit: () => void }) {
  return (
    <Card title="Screen">
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          description={
            config.band === "custom" && config.area
              ? "Selected area · " +
                config.area
                  .slice(2)
                  .map((n) => `${Math.round(n * 100)}%`)
                  .join(" × ")
              : "Entire screen"
          }
          onClick={edit}
        >
          Choose area
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label="Enhanced OCR"
          description="Enlarge small text and boost contrast. Uses more CPU."
          checked={config.enhancedOCR === true}
          onChange={(enhancedOCR) => change({ enhancedOCR })}
        />
      </PanelSectionRow>
      {!config.manual && (
        <PanelSectionRow>
          <ToggleField
            label="Wait 5 seconds"
            description="Give yourself time to close the menu before reading starts."
            checked={config.delay === START_DELAY}
            onChange={(on) => change({ delay: on ? START_DELAY : 0 })}
          />
        </PanelSectionRow>
      )}
    </Card>
  );
}

const modes = [
  ["Manual", "Read on shortcut only.", accents.Model, "M5 4h14v16H5z M9 8l6 4-6 4z"],
  [
    "On input",
    "Read after a button press.",
    accents.Keys,
    "M6 6h12l4 12h-4l-3-3H9l-3 3H2z M7 9v4 M5 11h4 M15 10h1 M17 12h1",
  ],
  [
    "Automatic",
    "Read when the text changes.",
    accents.Words,
    "M20 9a9 9 0 1 0 0 6 M20 4v5h-5 M12 7v5l3 2",
  ],
] as const;
export function WhenToTranslate({
  config,
  change,
  detailed = false,
}: Controls & { detailed?: boolean }) {
  const active = config.manual ? 0 : config.onInput ? 1 : 2;
  return (
    <>
      <style>{`[aria-label="When to translate"] [aria-pressed]:is(:focus,.gpfocus){outline:3px solid white;outline-offset:1px;z-index:1}`}</style>
      <Focusable
        role="group"
        aria-label="When to translate"
        flow-children="horizontal"
        style={{ display: "flex", gap: detailed ? 10 : 4 }}
      >
        {modes.map(([label, description, color, path], i) => (
          <DialogButton
            key={label}
            {...{ "aria-label": label, "aria-pressed": active === i }}
            onClick={() => change({ manual: i === 0, onInput: i === 1 })}
            style={{
              ...choiceStyle,
              flex: 1,
              flexDirection: "column",
              gap: 4,
              position: "relative",
              padding: detailed ? "12px 6px" : "8px 0",
              fontSize: detailed ? "1em" : "14px",
              background: active === i ? color : "#151a22",
              color: active === i ? "#111720" : color,
              textAlign: "center",
              border: `1px solid ${color}`,
            }}
          >
            {i === active && (
              <span aria-hidden="true" style={{ position: "absolute", right: 5, top: 2 }}>
                ✓
              </span>
            )}
            <Icon path={path} />
            <strong>{label}</strong>
            {detailed && (
              <span
                style={{
                  fontSize: "0.86em",
                  fontWeight: 400,
                  color: active === i ? "inherit" : muted,
                }}
              >
                {description}
              </span>
            )}
          </DialogButton>
        ))}
      </Focusable>
      {!detailed && (
        <div style={{ fontSize: 15, color: muted, marginTop: 5 }}>{modes[active][1]}</div>
      )}
    </>
  );
}
