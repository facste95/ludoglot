import {
  ButtonItem,
  DropdownItem,
  PanelSection,
  PanelSectionRow as Row,
  ToggleField,
  TextField,
} from "@decky/ui";
import { useState, useEffect } from "react";
import type { AI } from "./ai";
import type { Status } from "./session";
import { rpc } from "./rpc";

const story = {
  characters: "Personaggi",
  setting: "Ambientazione",
  context: "Aggiorna il contesto",
  glossary: "Analizza il glossario",
  suggest: "Suggerisci termini",
  autoAdd: "Aggiungi automaticamente",
  consistency: "Coerenza terminologica",
  tone: "Tono",
  review: "Revisione",
};
const visual = {
  auto: "Analisi automatica dei nuovi layout",
  areas: "Aree",
  types: "Tipi di testo",
  font: "Carattere simile",
  size: "Dimensione",
  color: "Colore",
  align: "Allineamento",
  position: "Posizione",
  background: "Sfondo",
  save: "Salva stili nel profilo",
  reuse: "Riusa stili",
};
export const defaultVisual = [
  "areas",
  "types",
  "size",
  "color",
  "align",
  "position",
  "background",
  "reuse",
];
export function Options({
  ai,
  change,
  anonymous,
}: {
  ai: AI;
  change: (patch: Partial<AI>) => void;
  anonymous: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const checks = (key: "story" | "visual", labels: Record<string, string>) => {
    const selected = ai[key] ?? [];
    return Object.entries(labels).map(([id, label]) => (
      <Row key={key + id}>
        <ToggleField
          label={label}
          checked={selected.includes(id)}
          disabled={
            (id === "autoAdd" && !selected.includes("suggest")) || (id === "save" && anonymous)
          }
          onChange={(on) =>
            change({
              [key]: on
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
        <PanelSection title="Narrativa">{checks("story", story)}</PanelSection>
      )}
      <PanelSection title="Aspetto">
        <Row>
          <DropdownItem
            label="Visualizzazione"
            selectedOption={ai.display}
            rgOptions={[
              { data: "classic", label: "Sottotitoli" },
              { data: "adaptive", label: "Overlay adattivo" },
              { data: "replace", label: "Sostituzione se affidabile" },
            ]}
            onChange={(o) => change({ display: o.data })}
          />
        </Row>
        {ai.display !== "classic" && checks("visual", visual)}
      </PanelSection>
      <PanelSection title="Tempi">
        <Row>
          <ToggleField
            label="Regola frequenza e timeout"
            checked={expanded}
            onChange={setExpanded}
          />
        </Row>
        {expanded &&
          Object.entries({
            ocr: "OCR",
            translation: "Traduzione",
            analysis: "Narrativa",
            graphics: "Grafica",
          }).map(([key, title]) => {
            if (
              (key === "analysis" && ["off", "joint"].includes(ai.analysis.provider)) ||
              (key === "graphics" && ai.graphics?.provider === "off")
            )
              return null;
            const pair = ai.timing![key];
            return [0, 1].map((i) => (
              <Row key={key + i}>
                <DropdownItem
                  label={title + (i ? " · massimo (s)" : " · intervallo (ms)")}
                  selectedOption={pair[i]}
                  rgOptions={(i
                    ? [1, 2, 4, 8, 15, 25, 30, 45, 60, 90, 120, 180]
                    : [0, 250, 500, 1000, 2000, 3000, 5000, 10000, 30000, 60000, 120000]
                  ).map((data) => ({ data, label: String(data) }))}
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
export function VisualTools({ session }: { session: Status }) {
  const [feedback, setFeedback] = useState("");
  const [index, setIndex] = useState(0);
  const regions = session.regions ?? [];
  const current = regions[index];
  const version = JSON.stringify(regions);
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  useEffect(() => {
    setIndex(0);
    setDraft({});
  }, [version, session.layout]);
  async function apply(reset: boolean) {
    const size = Number(draft.size ?? current.size);
    if (!reset && (!Number.isFinite(size) || size < 8 || size > 160)) {
      setFeedback("Scegli una dimensione tra 8 e 160.");
      return;
    }
    try {
      const ok = await rpc(
        "correct",
        session.layout ?? "",
        reset ? [] : regions.map((r, i) => (i === index ? { ...r, ...draft, size } : r)),
      );
      setFeedback(ok ? "Stili aggiornati" : "Controlla i valori");
      if (ok) setDraft({});
    } catch {
      setFeedback("Modifica non riuscita");
    }
  }
  return (
    <PanelSection title="Stili della partita">
      <Row>
        <ButtonItem
          description={feedback || "Chiudi il menu per riprendere la lettura."}
          onClick={() =>
            void rpc("analyze").then(
              (ok) => setFeedback(ok ? "Analisi richiesta" : "Scegli un modello visivo"),
              () => setFeedback("Comando non riuscito"),
            )
          }
        >
          Analizza schermata adesso
        </ButtonItem>
      </Row>
      {current && (
        <>
          <Row>
            <DropdownItem
              label="Regione"
              selectedOption={index}
              rgOptions={regions.map((r, data) => ({
                data,
                label: String(data + 1) + " · " + r.kind,
              }))}
              onChange={(o) => {
                setIndex(o.data);
                setDraft({});
              }}
            />
          </Row>
          {Object.entries({
            align: {
              label: "Allineamento",
              items: { left: "Sinistra", center: "Centro", right: "Destra" },
            },
            font: {
              label: "Carattere",
              items: { sans: "Lineare", serif: "Con grazie", mono: "Monospazio" },
            },
          }).map(([key, { label, items }]) => (
            <Row key={key}>
              <DropdownItem
                label={label}
                selectedOption={String(draft[key] ?? current[key])}
                rgOptions={Object.entries(items).map(([data, label]) => ({ data, label }))}
                onChange={(option) => setDraft({ ...draft, [key]: option.data })}
              />
            </Row>
          ))}
          {Object.entries({
            color: "Colore #RRGGBB",
            background: "Sfondo #RRGGBB",
            size: "Dimensione",
          }).map(([key, label]) => (
            <Row key={key}>
              <TextField
                label={label}
                value={String(draft[key] ?? current[key])}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    [key]: e.target.value,
                  })
                }
              />
            </Row>
          ))}
          <Row>
            <ButtonItem onClick={() => void apply(false)}>Applica correzione</ButtonItem>
          </Row>
          <Row>
            <ButtonItem onClick={() => void apply(true)}>Ripristina layout</ButtonItem>
          </Row>
        </>
      )}
    </PanelSection>
  );
}
