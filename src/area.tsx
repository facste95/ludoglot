import {
  ButtonItem,
  DropdownItem,
  PanelSection,
  PanelSectionRow,
  SliderField,
  ToggleField,
} from "@decky/ui";
import { readingPreset } from "./advanced";
import { type AI, PRESETS, pace } from "./ai";
import { areaFor } from "./display";
import { type Settings, START_DELAY } from "./session";
import { Shortcuts } from "./shortcuts";

// The sliders show percentages. Keep the original fractional positions until the user moves one.
function BoundsFields({
  values,
  minSize,
  change,
}: {
  values: number[];
  minSize: number;
  change: (index: number, percent: number) => void;
}) {
  return (
    <>
      {["Left", "Top", "Width", "Height"].map((label, i) => {
        const min = i < 2 ? 0 : minSize;
        // A decimal such as 0.8 must leave the entire remaining 20% available.
        const max = Math.floor(100 - values[(i + 2) % 4] + 1e-8);
        const value = Math.round(values[i]);
        return (
          <PanelSectionRow key={label}>
            {max > min ? (
              <SliderField
                label={label}
                min={min}
                max={max}
                step={1}
                valueSuffix="%"
                showValue
                value={Math.min(max, Math.max(min, value))}
                onChange={(v) => change(i, v)}
              />
            ) : (
              <div>{`${label} · ${value}%`}</div>
            )}
          </PanelSectionRow>
        );
      })}
    </>
  );
}

/** What to read, when, and with which buttons. */
export function AreaSettings({
  ai,
  draft,
  setDraft,
  config,
  change,
}: {
  ai: AI;
  draft?: number[];
  setDraft: (value?: number[]) => void;
  config: Settings;
  change: (next: Partial<Settings>) => void;
}) {
  const preset = readingPreset(ai);
  const edit = () =>
    setDraft((config.area ?? [0.1, 0.2, 0.8, 0.6]).map((n) => Math.round(n * 100)));
  return (
    <PanelSection title="Screen">
      <PanelSectionRow>
        <DropdownItem
          label="Area to read"
          selectedOption={draft ? "custom" : config.band}
          rgOptions={[
            { data: "whole", label: "Entire screen" },
            { data: "custom", label: "Custom" },
          ]}
          onChange={(o) => {
            if (o.data === "custom") edit();
            else {
              setDraft(undefined);
              change({ band: o.data, area: undefined });
            }
          }}
        />
      </PanelSectionRow>
      {!draft && config.band === "custom" && (
        <PanelSectionRow>
          <ButtonItem onClick={edit}>Edit area</ButtonItem>
        </PanelSectionRow>
      )}
      {draft && (
        <>
          <PanelSectionRow>
            <div
              style={{
                position: "relative",
                width: "100%",
                aspectRatio: "16 / 10",
                background: "#101a26",
              }}
            >
              <div
                style={{
                  position: "absolute",
                  boxSizing: "border-box",
                  border: "2px solid #73d5ff",
                  background: "#167bb766",
                  left: `${draft[0]}%`,
                  top: `${draft[1]}%`,
                  width: `${draft[2]}%`,
                  height: `${draft[3]}%`,
                }}
              />
            </div>
          </PanelSectionRow>
          <BoundsFields
            values={draft}
            minSize={5}
            change={(i, n) => setDraft(draft.map((v, j) => (i === j ? n : v)))}
          />
          <PanelSectionRow>
            <ButtonItem
              onClick={() => {
                change({
                  band: "custom",
                  area: areaFor(draft[0], draft[1], draft[2], draft[3]),
                });
                setDraft(undefined);
              }}
            >
              Confirm area
            </ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem onClick={() => setDraft(undefined)}>Cancel</ButtonItem>
          </PanelSectionRow>
        </>
      )}
      <PanelSectionRow>
        <DropdownItem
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
          description="Increase local contrast and enlarge small text before recognition. Uses more CPU and may slow down reading."
          checked={config.enhancedOCR === true}
          onChange={(enhancedOCR) => change({ enhancedOCR })}
        />
      </PanelSectionRow>
      <Shortcuts config={config} change={change} />
      {config.manual && (
        <PanelSectionRow>
          <div>
            Press to translate. Press again to hide the same page or read a new one. Choose buttons
            unused by the game.
          </div>
        </PanelSectionRow>
      )}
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
