import { ButtonItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { readingPreset } from "./advanced";
import { type AI, PRESETS, pace } from "./ai";
import { Select } from "./select";
import { type Settings, START_DELAY } from "./session";

export function AreaSettings({
  ai,
  edit,
  config,
  change,
}: {
  ai: AI;
  edit: () => void;
  config: Settings;
  change: (next: Partial<Settings>) => void;
}) {
  const preset = readingPreset(ai);
  return (
    <PanelSection>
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
        <Select
          label="Reading preset"
          description={
            config.manual
              ? "Read on shortcut only."
              : config.onInput
                ? "Read after a button press."
                : "Read automatically at the selected pace."
          }
          selectedOption={config.manual ? 0 : config.onInput ? -2 : (preset ?? -1)}
          rgOptions={[
            { data: 0, label: "Manual" },
            { data: -2, label: "On input" },
            ...PRESETS.map((p) => ({ ...p, label: `Automatic · ${p.label}` })),
            ...(!preset ? [{ data: -1, label: "Custom" }] : []),
          ]}
          onChange={({ data }) =>
            change(
              data > 0
                ? {
                    manual: false,
                    onInput: false,
                    options: {
                      ...config.options,
                      timing: pace(data, ai.translation.provider === "local"),
                    },
                  }
                : { manual: data === 0, onInput: data === -2 },
            )
          }
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label="Enhanced OCR"
          description="Enlarge small text and boost contrast. Uses more CPU."
          checked={config.enhancedOCR === true}
          onChange={(enhancedOCR) => change({ enhancedOCR })}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label="Wait 5 seconds"
          checked={config.delay === START_DELAY}
          onChange={(on) => change({ delay: on ? START_DELAY : 0 })}
        />
      </PanelSectionRow>
    </PanelSection>
  );
}
