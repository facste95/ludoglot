import { PanelSectionRow as Row, SliderField, ToggleField } from "@decky/ui";
import { useState } from "react";
import { type AI, isGoogle, PRESETS, pace } from "./ai";
import { Preview } from "./preview";
import { Select } from "./select";
import { Card } from "./theme";

const story: Record<string, { label: string; description: string }> = {
  context: {
    label: "Remember the dialogue",
    description:
      "Keeps notes on who is present and what happens, so the next lines have the right tone.",
  },
  suggest: {
    label: "Suggest names",
    description: "Proposes characters and places. Nothing changes until you accept one.",
  },
  autoAdd: {
    label: "Accept names automatically",
    description: "Saves them without asking. They only advise the model, unlike your own rules.",
  },
};
const fonts = { sans: "Sans serif", serif: "Serif", mono: "Monospace", legible: "Easy to read" };
const scales = [125, 150, 175, 200];
const colors = {
  "": "Automatic",
  "#ffffff": "White",
  "#000000": "Black",
  "#142237": "Midnight",
  "#34383f": "Charcoal",
  "#ffe8ac": "Ivory",
  "#ffca54": "Gold",
  "#7be8f9": "Sky blue",
  "#91f5b2": "Mint",
};
const list = (values: Record<string, string>) =>
  Object.entries(values).map(([data, label]) => ({ data, label }));
function timingOptions(value: number, timeout: boolean) {
  const values = timeout
    ? [1, 2, 4, 8, 15, 25, 30, 45, 60, 90, 120, 180]
    : [0, 250, 500, 1000, 1500, 2000, 3000, 5000, 10000, 15000, 30000, 60000, 90000, 120000];
  if (!values.includes(value)) values.push(value);
  return values.sort((a, b) => a - b).map((data) => ({ data, label: String(data) }));
}

/** Hy-MT3 and Google cannot read notes, so the context model checks their dialogue with them. */
const checksDialogue = ({ translation: { provider, model } }: AI) =>
  isGoogle(provider) || (provider === "local" && model === "hy-mt3");

function timingRows(ai: AI, manual: boolean) {
  const separateAnalysis =
    !["off", "joint"].includes(ai.analysis.provider) && ai.story?.some((key) => key !== "autoAdd");
  return [
    { key: "ocr", title: "OCR", fields: manual ? [1] : [0, 1] },
    { key: "translation", title: "Translation", fields: [0, 1] },
    ...(separateAnalysis ? [{ key: "analysis", title: "Context", fields: [0, 1] }] : []),
  ];
}

function readingPreset(ai: AI) {
  const rows = timingRows(ai, false);
  return PRESETS.map((o) => o.data).find((ms) => {
    const defaults: Record<string, number[]> = pace(ms, ai.translation.provider === "local");
    return rows.every(({ key, fields }) =>
      fields.every((i) => ai.timing?.[key]?.[i] === defaults[key][i]),
    );
  });
}

type Options = { ai: AI; change: (patch: Partial<AI>) => void };
export function ContextOptions({ ai, change }: Options) {
  if (ai.analysis.provider === "off") return null;
  const selected = ai.story ?? [];
  const checks = Object.entries(story).map(([id, { label, description }]) => (
    <Row key={id}>
      <ToggleField
        label={label}
        description={
          id === "context" && checksDialogue(ai)
            ? "The translation appears at once. Then this model checks the dialogue and corrects it."
            : description
        }
        checked={selected.includes(id)}
        disabled={id === "autoAdd" && !selected.includes("suggest")}
        onChange={(on) =>
          change({
            story: on
              ? [...selected, id]
              : selected.filter((v) => v !== id && (id !== "suggest" || v !== "autoAdd")),
          })
        }
      />
    </Row>
  ));
  return <Card title="Story">{checks}</Card>;
}

export function Look({ ai, change, anonymous }: Options & { anonymous: boolean }) {
  const base = ai.baseStyle ?? {};
  return (
    <div className="ludoglot-look">
      <style>{`
        .ludoglot-look { display: grid; grid-template-columns: minmax(0, 1fr) 44%; align-items: start; gap: 24px; }
        .ludoglot-look > .ludoglot-preview { position: sticky; top: 12px; }
        @media (max-width: 899px) {
          .ludoglot-look { grid-template-columns: minmax(0, 1fr) 40%; gap: 16px; }
        }
      `}</style>
      <div>
        <Card title="Text">
          {anonymous && <Row>Temporary for this session.</Row>}
          <Row>
            <Select
              label="Font"
              selectedOption={base.font ?? "sans"}
              rgOptions={list(fonts)}
              onChange={(o) => change({ baseStyle: { ...base, font: o.data } })}
            />
          </Row>
          <Row>
            <Select
              label="Text size"
              description="Long translations may still use smaller text."
              selectedOption={base.size ?? base.scale ?? 100}
              rgOptions={[
                { data: 100, label: "Same as the game" },
                ...scales.map((data) => ({ data, label: `${data}%` })),
                ...(base.scale && base.scale > 100 && !scales.includes(base.scale)
                  ? [{ data: base.scale, label: `${base.scale}%` }]
                  : []),
                ...(base.size ? [{ data: base.size, label: `Fixed · ${base.size}` }] : []),
              ]}
              onChange={({ data }) =>
                change({
                  baseStyle: { ...base, size: undefined, scale: data > 100 ? data : undefined },
                })
              }
            />
          </Row>
          {(["color", "background"] as const).map((key) => (
            <Row key={key}>
              <Select
                label={key === "color" ? "Text color" : "Background"}
                selectedOption={base[key] ?? ""}
                rgOptions={list(colors)}
                onChange={(o) => change({ baseStyle: { ...base, [key]: o.data || undefined } })}
              />
            </Row>
          ))}
          <Row>
            <SliderField
              label="Background opacity"
              min={0}
              max={100}
              step={10}
              showValue
              valueSuffix="%"
              value={base.opacity ?? 100}
              onChange={(opacity) => change({ baseStyle: { ...base, opacity } })}
            />
          </Row>
          {(base.opacity ?? 100) < 80 && <Row>The original text may show through.</Row>}
        </Card>
      </div>
      <div className="ludoglot-preview">
        <Preview style={base} />
      </div>
    </div>
  );
}

export function Timings({ ai, change, manual }: Options & { manual: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const rows = timingRows(ai, manual);
  return (
    <Card title="Timing">
      {!manual && (
        <Row>
          <Select
            label="Pace"
            selectedOption={readingPreset(ai) ?? -1}
            rgOptions={[...PRESETS, { data: -1, label: "Custom" }]}
            onChange={({ data }) => {
              if (data === -1) setExpanded(true);
              else change({ timing: pace(data, ai.translation.provider === "local") });
            }}
          />
        </Row>
      )}
      <Row>
        <ToggleField label="Advanced" checked={expanded} onChange={setExpanded} />
      </Row>
      {expanded &&
        rows.map(({ key, title, fields }) => {
          const pair = ai.timing?.[key];
          if (!pair) return null;
          return fields.map((i) => (
            <Row key={key + i}>
              <Select
                label={title + (i ? " · timeout (s)" : " · interval (ms)")}
                selectedOption={pair[i]}
                rgOptions={timingOptions(pair[i], i === 1)}
                onChange={(o) =>
                  change({
                    timing: {
                      ...ai.timing,
                      [key]: pair.map((v, j) => (j === i ? o.data : v)),
                    },
                  })
                }
              />
            </Row>
          ));
        })}
    </Card>
  );
}
