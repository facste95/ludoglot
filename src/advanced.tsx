import { DropdownItem, PanelSection, PanelSectionRow as Row, ToggleField } from "@decky/ui";
import { useState, type ReactNode } from "react";
import { type AI, BALANCED, PRESETS, pace } from "./ai";

const story = {
  characters: "Characters",
  setting: "Setting",
  context: "Update context",
  glossary: "Analyze glossary",
  suggest: "Suggest terms",
  autoAdd: "Add suggestions automatically",
  consistency: "Consistent terminology",
  tone: "Tone",
  review: "Review",
};
const visual = {
  auto: "Analyze new layouts automatically",
  areas: "Text regions",
  types: "Text types",
  font: "Match font family",
  size: "Size",
  color: "Text color",
  align: "Alignment",
  position: "Position",
  background: "Background",
  save: "Save styles to profile",
  reuse: "Reuse styles",
};
export const defaultVisual = [
  "auto",
  "font",
  "save",
  "areas",
  "types",
  "size",
  "color",
  "align",
  "position",
  "background",
  "reuse",
];
function timingOptions(value: number, timeout: boolean) {
  const values = timeout
    ? [1, 2, 4, 8, 15, 25, 30, 45, 60, 90, 120, 180]
    : [0, 250, 500, 1000, 1500, 2000, 3000, 5000, 10000, 15000, 30000, 60000, 90000, 120000];
  if (!values.includes(value)) values.push(value);
  return values.sort((a, b) => a - b).map((data) => ({ data, label: String(data) }));
}

export function Options({
  ai,
  change,
  anonymous,
  manual,
  graphicsProvider,
}: {
  ai: AI;
  manual: boolean;
  graphicsProvider: ReactNode;
  change: (patch: Partial<AI>) => void;
  anonymous: boolean;
}) {
  const separateAnalysis =
    !["off", "joint"].includes(ai.analysis.provider) && ai.story?.some((key) => key !== "autoAdd");
  const [expanded, setExpanded] = useState(false);
  const [narrative, setNarrative] = useState(false);
  const [appearance, setAppearance] = useState(false);
  const rows = [
    { key: "ocr", title: "OCR", fields: manual ? [1] : [0, 1] },
    { key: "translation", title: "Translation", fields: [0, 1] },
    ...(separateAnalysis ? [{ key: "analysis", title: "Narrative", fields: [0, 1] }] : []),
    ...(ai.graphics?.provider !== "off"
      ? [{ key: "graphics", title: "Graphics", fields: [0, 1] }]
      : []),
  ];
  const matches = PRESETS.map((o) => o.data).filter((ms) => {
    const defaults: Record<string, number[]> = pace(ms, ai.translation.provider === "local");
    return rows.every(({ key, fields }) =>
      fields.every((i) => ai.timing?.[key]?.[i] === defaults[key][i]),
    );
  });
  const preset =
    matches.find((ms) => ms === ai.timing?.ocr[0]) ??
    (matches.includes(BALANCED) ? BALANCED : matches[0]);
  const checks = (key: "story" | "visual", labels: Record<string, string>) => {
    const selected = ai[key] ?? [];
    return Object.entries(labels)
      .filter(([id]) => !ai.linked || id !== "auto")
      .map(([id, label]) => {
        const unavailable = id === "save" && anonymous;
        return (
          <Row key={key + id}>
            <ToggleField
              label={label}
              checked={selected.includes(id) && !unavailable}
              disabled={(id === "autoAdd" && !selected.includes("suggest")) || unavailable}
              onChange={(on) =>
                change({
                  [key]: on
                    ? [...selected, id]
                    : selected.filter((v) => v !== id && (id !== "suggest" || v !== "autoAdd")),
                })
              }
            />
          </Row>
        );
      });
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
          {narrative && checks("story", story)}
        </PanelSection>
      )}
      {graphicsProvider}
      {ai.graphics?.provider !== "off" && (
        <PanelSection title={ai.linked ? "Graphics analysis" : "Appearance"}>
          <Row>
            <ToggleField label="Style options" checked={appearance} onChange={setAppearance} />
          </Row>
          {appearance && checks("visual", visual)}
        </PanelSection>
      )}
      <PanelSection title="Timing">
        <Row>
          <DropdownItem
            label="Reading preset"
            description="This also changes timing for inactive models."
            selectedOption={preset ?? -1}
            rgOptions={[...(!preset ? [{ data: -1, label: "Custom" }] : []), ...PRESETS]}
            onChange={({ data }) => {
              if (data > 0) change({ timing: pace(data, ai.translation.provider === "local") });
            }}
          />
        </Row>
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
