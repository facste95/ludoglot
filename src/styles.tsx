import {
  ButtonItem,
  DropdownItem,
  PanelSection,
  PanelSectionRow as Row,
  ToggleField,
  TextField,
} from "@decky/ui";
import { useState, useEffect } from "react";
import { BoundsFields } from "./bounds";
import { labelLook } from "./display";
import { currentGame } from "./steam";
import type { Status, Region } from "./session";
import { rpc, type Regions, type StyleLibrary } from "./rpc";

// Same range as the shared profile validator in styles.py.
const MIN_SIZE = 8;
const MAX_SIZE = 160;
type Draft = Partial<Omit<Region, "size"> & { size: string }>;
const samples: Record<string, string> = {
  dialogue: "Open the gate.",
  menu: "Settings",
  name: "Avery",
  description: "A small iron key.",
  choice: "Ask for help",
  check: "Success",
  tooltip: "Hold to inspect",
  other: "Chapter one",
};
const title = (kind: string) => kind.charAt(0).toUpperCase() + kind.slice(1);
const kinds = Object.fromEntries(Object.keys(samples).map((kind) => [kind, title(kind)]));

export function SavedStyles({
  game,
  initial,
  onSave,
}: {
  game: number;
  initial: StyleLibrary;
  onSave: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [library, setLibrary] = useState(initial);
  const [choice, choose] = useState("");
  const layouts = Object.keys(library).sort();
  const layout = layouts.includes(choice) ? choice : layouts[0];
  if (!layout) return null;
  const previous = library[layout];
  async function save(next: Regions) {
    if (currentGame().id !== game) return false;
    onSave();
    if (!(await rpc("save_styles", game, layout, next, previous))) return false;
    setLibrary((before) => {
      const updated = { ...before };
      if (next.length) updated[layout] = next;
      else delete updated[layout];
      return updated;
    });
    return true;
  }
  return (
    <PanelSection>
      <Row>
        <ToggleField
          label="Saved styles"
          description={layouts.length + (layouts.length === 1 ? " layout" : " layouts")}
          checked={expanded}
          onChange={setExpanded}
        />
      </Row>
      {expanded && (
        <>
          <Row>
            <DropdownItem
              label="Layout"
              selectedOption={layout}
              rgOptions={layouts.map((key, i) => ({
                data: key,
                label:
                  String(i + 1) +
                  " · " +
                  [...new Set(library[key].map((r) => title(r.kind)))].join(", "),
              }))}
              onChange={(v) => choose(v.data)}
            />
          </Row>
          <StyleFields key={layout} regions={previous} save={save} />
        </>
      )}
    </PanelSection>
  );
}

export function VisualTools({
  session,
  canAnalyze,
  game,
}: {
  session: Status;
  canAnalyze: boolean;
  game: number;
}) {
  const [feedback, setFeedback] = useState("");
  const regions = session.regions ?? [];
  if (!canAnalyze && !regions.length) return null;
  return (
    <PanelSection title="Game styles">
      {canAnalyze && (
        <Row>
          <ButtonItem
            description={feedback || "Close the menu to resume reading."}
            onClick={() => {
              if (currentGame().id !== game) return;
              void rpc("analyze").then(
                (ok) => setFeedback(ok ? "Analysis requested" : "Choose a vision model"),
                () => setFeedback("Command failed"),
              );
            }}
          >
            Analyze screen now
          </ButtonItem>
        </Row>
      )}
      {!!regions.length && (
        <StyleFields
          regions={regions}
          save={async (next) =>
            currentGame().id === game && rpc("correct", session.layout ?? "", next, regions)
          }
        />
      )}
    </PanelSection>
  );
}

function StyleFields({
  regions,
  save,
}: {
  regions: Regions;
  save: (next: Regions) => Promise<boolean>;
}) {
  const [selection, select] = useState(0);
  const index = selection < regions.length ? selection : 0;
  const current = regions[index];
  const [draft, setDraft] = useState<Draft>({});
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<"remove" | "reset">();
  const [feedback, setFeedback] = useState("");
  const version = JSON.stringify(regions);
  useEffect(() => {
    setDraft({});
    setConfirm(undefined);
  }, [version, index]);
  if (!current) return null;
  const preview = { ...current, ...draft };

  async function apply(action: "edit" | "remove" | "reset") {
    if (busy) return;
    const size = Number(preview.size);
    if (action === "edit" && (!Number.isFinite(size) || size < MIN_SIZE || size > MAX_SIZE)) {
      setFeedback(`Choose a size between ${MIN_SIZE} and ${MAX_SIZE}.`);
      return;
    }
    const items = [...regions];
    if (action === "edit") items[index] = { ...preview, size, confidence: 1 };
    else if (action === "remove") items.splice(index, 1);
    else items.length = 0;
    setBusy(true);
    try {
      if (await save(items)) {
        setFeedback("Styles updated");
        setDraft({});
        setConfirm(undefined);
        if (action === "remove") select(0);
      } else {
        setFeedback("Check the values. Reopen the Decky panel to reload saved styles.");
      }
    } catch {
      setFeedback("Could not save changes");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Row>
        <DropdownItem
          label="Region"
          disabled={busy}
          selectedOption={index}
          rgOptions={regions.map((r, data) => ({
            data,
            label: String(data + 1) + " · " + title(r.kind),
          }))}
          onChange={(o) => {
            select(o.data);
            setFeedback("");
          }}
        />
      </Row>
      <Row>
        <div
          style={{
            ...labelLook(preview),
            boxSizing: "border-box",
            width: "100%",
            padding: "6px 12px",
            overflowWrap: "anywhere",
            fontSize: Math.min(36, Math.max(11, Number(preview.size) || 18)),
          }}
        >
          {samples[preview.kind] ?? "Sample text"}
        </div>
      </Row>
      {(
        [
          { key: "kind", label: "Text type", items: kinds },
          {
            key: "align",
            label: "Alignment",
            items: { left: "Left", center: "Center", right: "Right" },
          },
          {
            key: "font",
            label: "Font",
            items: { sans: "Sans serif", serif: "Serif", mono: "Monospace" },
          },
        ] as const
      ).map(({ key, label, items }) => (
        <Row key={key}>
          <DropdownItem
            label={label}
            disabled={busy}
            selectedOption={preview[key]}
            rgOptions={Object.entries(items).map(([data, label]) => ({ data, label }))}
            onChange={(o) => setDraft({ ...draft, [key]: o.data })}
          />
        </Row>
      ))}
      {(
        [
          ["color", "Text · #RRGGBB"],
          ["background", "Background · #RRGGBB"],
          ["size", "Size"],
        ] as const
      ).map(([key, label]) => (
        <Row key={key}>
          <TextField
            label={label}
            disabled={busy}
            value={String(preview[key])}
            onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
          />
        </Row>
      ))}
      {preview.box?.length === 4 && (
        <RegionBounds
          box={preview.box}
          disabled={busy}
          onChange={(box) => setDraft({ ...draft, box })}
        />
      )}
      {feedback && (
        <Row>
          <div role="status">{feedback}</div>
        </Row>
      )}
      {confirm ? (
        <>
          <Row>
            <ButtonItem
              disabled={busy}
              description={
                confirm === "reset"
                  ? "Remove all styles in this layout?"
                  : "Remove the selected style?"
              }
              onClick={() => void apply(confirm)}
            >
              Confirm removal
            </ButtonItem>
          </Row>
          <Row>
            <ButtonItem disabled={busy} onClick={() => setConfirm(undefined)}>
              Cancel
            </ButtonItem>
          </Row>
        </>
      ) : (
        <>
          <Row>
            <ButtonItem disabled={busy} onClick={() => void apply("edit")}>
              Apply changes
            </ButtonItem>
          </Row>
          <Row>
            <ButtonItem disabled={busy} onClick={() => setConfirm("remove")}>
              Remove style
            </ButtonItem>
          </Row>
          <Row>
            <ButtonItem disabled={busy} onClick={() => setConfirm("reset")}>
              Reset layout
            </ButtonItem>
          </Row>
        </>
      )}
    </>
  );
}

function RegionBounds({
  box,
  disabled,
  onChange,
}: {
  box: number[];
  disabled: boolean;
  onChange: (value: number[]) => void;
}) {
  const [bounds, setBounds] = useState(false);
  return (
    <>
      <Row>
        <ToggleField label="Region bounds" checked={bounds} onChange={setBounds} />
      </Row>
      {bounds && (
        <BoundsFields
          disabled={disabled}
          values={box.map((n) => n * 100)}
          minSize={1}
          change={(i, v) => {
            const room = 1 - box[(i + 2) % 4];
            onChange(box.map((n, j) => (i === j ? Math.min(room, v / 100) : n)));
          }}
        />
      )}
    </>
  );
}
