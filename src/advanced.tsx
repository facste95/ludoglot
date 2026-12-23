import { DropdownItem, PanelSection, PanelSectionRow as Row, ToggleField } from "@decky/ui";
import { useState } from "react";
import { type AI, PRESETS, pace } from "./ai";
import { labelLook } from "./display";

const story = {
  characters: "Character names and aliases",
  setting: "Places and setting",
  context: "Current scene",
};
const terminology = {
  glossary: "Analyze glossary",
  suggest: "Suggest terms",
  autoAdd: "Add suggestions automatically",
  consistency: "Consistent terminology",
  tone: "Tone",
  review: "Check numbers and negations",
};
const fonts = { sans: "Sans serif", serif: "Serif", mono: "Monospace" };
const sizes = [14, 16, 18, 20, 22, 24, 28, 32, 36, 40, 48];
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

function timingRows(ai: AI, manual: boolean) {
  const separateAnalysis =
    !["off", "joint"].includes(ai.analysis.provider) && ai.story?.some((key) => key !== "autoAdd");
  return [
    { key: "ocr", title: "OCR", fields: manual ? [1] : [0, 1] },
    { key: "translation", title: "Translation", fields: [0, 1] },
    ...(separateAnalysis ? [{ key: "analysis", title: "Narrative", fields: [0, 1] }] : []),
  ];
}

export function readingPreset(ai: AI) {
  const rows = timingRows(ai, false);
  return PRESETS.map((o) => o.data).find((ms) => {
    const defaults: Record<string, number[]> = pace(ms, ai.translation.provider === "local");
    return rows.every(({ key, fields }) =>
      fields.every((i) => ai.timing?.[key]?.[i] === defaults[key][i]),
    );
  });
}

export function Options({
  ai,
  change,
  anonymous,
  manual,
}: {
  ai: AI;
  manual: boolean;
  change: (patch: Partial<AI>) => void;
  anonymous: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const [narrative, setNarrative] = useState(false);
  const [baseOpen, setBaseOpen] = useState(false);
  const base = ai.baseStyle ?? {};
  const [details, setDetails] = useState(false);
  const rows = timingRows(ai, manual);
  const checks = (labels: Record<string, string>) => {
    const selected = ai.story ?? [];
    return Object.entries(labels).map(([id, label]) => (
      <Row key={id}>
        <ToggleField
          label={label}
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
  };
  return (
    <>
      {ai.analysis.provider !== "off" && (
        <PanelSection title="Narrative analysis">
          <Row>
            <ToggleField
              label="Narrative options"
              checked={narrative}
              description={
                ai.analysis.provider === "joint"
                  ? "Uses the translation model and its timing."
                  : undefined
              }
              onChange={setNarrative}
            />
          </Row>
          {narrative && (
            <>
              {checks(story)}
              <Row>
                <ToggleField
                  label="Glossary and translation checks"
                  checked={details}
                  onChange={setDetails}
                />
              </Row>
              {details && checks(terminology)}
            </>
          )}
        </PanelSection>
      )}
      <PanelSection title="Base style">
        <Row>
          <ToggleField
            label="Font, colors and opacity"
            checked={baseOpen}
            description={
              anonymous
                ? "Temporary for this session."
                : "Saved for this game when translation starts."
            }
            onChange={setBaseOpen}
          />
        </Row>
        {baseOpen && (
          <>
            <Row>
              <div style={{ ...labelLook({ ...base, customInk: !!base.color }), padding: "8px" }}>
                Sample text
              </div>
            </Row>
            <Row>
              <DropdownItem
                label="Font"
                selectedOption={base.font ?? "sans"}
                rgOptions={list(fonts)}
                onChange={(o) => change({ baseStyle: { ...base, font: o.data } })}
              />
            </Row>
            <Row>
              <DropdownItem
                label="Text size"
                description="Long translations may still use smaller text."
                selectedOption={base.size ?? 0}
                rgOptions={[
                  { data: 0, label: "Same as the game" },
                  ...sizes.map((data) => ({ data, label: String(data) })),
                ]}
                onChange={(o) => change({ baseStyle: { ...base, size: o.data || undefined } })}
              />
            </Row>
            {(["color", "background"] as const).map((key) => (
              <Row key={key}>
                <DropdownItem
                  label={key === "color" ? "Text color" : "Background"}
                  selectedOption={base[key] ?? ""}
                  rgOptions={list(colors)}
                  onChange={(o) => change({ baseStyle: { ...base, [key]: o.data || undefined } })}
                />
              </Row>
            ))}
            <Row>
              <DropdownItem
                label="Background opacity"
                selectedOption={base.opacity ?? 100}
                rgOptions={Array.from({ length: 11 }, (_, i) => ({
                  data: i * 10,
                  label: `${i * 10}%`,
                }))}
                onChange={(o) => change({ baseStyle: { ...base, opacity: o.data } })}
              />
            </Row>
            {(base.opacity ?? 100) < 80 && <Row>The original text may show through.</Row>}
          </>
        )}
      </PanelSection>
      <PanelSection title="Timing">
        <Row>
          <ToggleField label="Frequency and timeouts" checked={expanded} onChange={setExpanded} />
        </Row>
        {expanded &&
          rows.map(({ key, title, fields }) => {
            const pair = ai.timing?.[key];
            if (!pair) return null;
            return fields.map((i) => (
              <Row key={key + i}>
                <DropdownItem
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
      </PanelSection>
    </>
  );
}
