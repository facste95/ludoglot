import { DropdownItem, PanelSection, PanelSectionRow as Row, ToggleField } from "@decky/ui";
import { useState } from "react";
import { type AI, PRESETS, pace } from "./ai";
import { labelLook } from "./display";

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

/** Hy-MT3 translates each text on its own, with the lines before it and without any notes. */
const readsNotes = (ai: AI) =>
  ai.translation.provider !== "local" || ai.translation.model !== "hy-mt3";

function timingRows(ai: AI, manual: boolean) {
  const separateAnalysis =
    !["off", "joint"].includes(ai.analysis.provider) &&
    ai.story?.some((key) => key === "suggest" || (key === "context" && readsNotes(ai)));
  return [
    { key: "ocr", title: "OCR", fields: manual ? [1] : [0, 1] },
    { key: "translation", title: "Translation", fields: [0, 1] },
    ...(separateAnalysis ? [{ key: "analysis", title: "Context", fields: [0, 1] }] : []),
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
  const [baseOpen, setBaseOpen] = useState(false);
  const base = ai.baseStyle ?? {};
  const rows = timingRows(ai, manual);
  const selected = ai.story ?? [];
  const checks = Object.entries(story).map(([id, { label, description }]) => (
    <Row key={id}>
      <ToggleField
        label={label}
        description={description}
        checked={selected.includes(id) && (id !== "context" || readsNotes(ai))}
        disabled={
          (id === "autoAdd" && !selected.includes("suggest")) ||
          (id === "context" && !readsNotes(ai))
        }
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
  return (
    <>
      {ai.analysis.provider !== "off" && (
        <PanelSection title="Context">
          {checks}
          {!readsNotes(ai) && (
            <Row>Hy-MT3 already reads the last lines by itself, so it does not use the notes.</Row>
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
