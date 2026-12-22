import { rpc } from "./rpc";
import { ButtonItem, DropdownItem, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useState } from "react";

type Artifact = { name: string; url: string; size: number };
export type Catalog = {
  profiles?: number[];
  vision?: Artifact & { installed: boolean; needed: number };
  sources: Record<string, string>;
  targets: Record<string, string>;
  models: Record<string, Artifact & { installed: boolean; needed: number }>;
  busy: string;
  message: string;
  progress: number;
  common: Artifact[];
  ocr: { size: number; needed: number; installed: boolean };
  free: number;
};

export const names: Record<string, string> = {
  "ocr-only": "OCR inglese",
  "hy-mt3": "Hy-MT3 1.8B",
  "gemma-vision": "Gemma 4 E2B + visione",
  qwen3: "Qwen3 0.6B",
  "gemma4-e2b": "Gemma 4 E2B · sperimentale",
};
const size = (n: number) => Math.ceil(n / 1e6) + " MB";

const POLL_MS = 500;
export function useCatalog(visible: boolean) {
  const [catalog, setCatalog] = useState<Catalog>();
  const [failure, setFailure] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!visible) return;
    let stale = false;
    let timer: ReturnType<typeof setTimeout>;
    async function read() {
      try {
        const next = await rpc("catalog");
        if (stale) return;
        setCatalog(next);
        setFailure("");
        if (next.busy) timer = setTimeout(read, POLL_MS);
      } catch {
        if (!stale) {
          timer = setTimeout(read, POLL_MS);
          setFailure("Riconnessione al catalogo…");
        }
      }
    }
    void read();
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [visible, revision]);
  return { catalog, failure, refresh: () => setRevision((n) => n + 1) };
}

type Props = {
  catalog: Catalog;
  model: string;
  allowOcr: boolean;
  change?: (model: string) => void;
  refresh: () => void;
};
export function Models({ catalog, model, change, refresh, allowOcr }: Props) {
  const [pending, setPending] = useState<"sending" | "refresh" | null>(null);
  const [error, setError] = useState("");
  const ocrOnly = model === "ocr-only";
  const item =
    model === "gemma-vision" ? catalog.vision : ocrOnly ? catalog.ocr : catalog.models[model];
  const busy = catalog.busy;
  useEffect(() => {
    setPending((state) => (state === "refresh" ? null : state));
    if (catalog.busy) setError("");
  }, [catalog]);
  async function action() {
    if (pending) return;
    setPending("sending");
    try {
      const ok = busy ? await rpc("cancel_install") : await rpc("install", model);
      setError(ok ? "" : "Comando non disponibile.");
    } catch {
      setError("Controlla la connessione a Decky.");
    } finally {
      setPending("refresh");
      refresh();
    }
  }
  return (
    <>
      {change && (
        <Row>
          <DropdownItem
            label="Modello locale"
            disabled={!!pending || !!busy}
            selectedOption={model}
            rgOptions={[
              ...(allowOcr ? [{ data: "ocr-only", label: "Solo OCR" }] : []),
              ...Object.entries(catalog.models).map(([id, m]) => ({
                data: id,
                label: (names[id] || m.name) + (m.installed ? " ✓" : ""),
              })),
            ]}
            onChange={(choice) => change(choice.data)}
          />
        </Row>
      )}
      {item && (
        <Row>
          <div
            style={{
              fontSize: "0.86em",
              lineHeight: 1.45,
              overflowWrap: "anywhere",
            }}
          >
            {ocrOnly ? (
              <>
                Solo OCR inglese · GitHub / DanielMYT, tesseract-ocr · {size(item.size)}
                {item.installed ? " · installato" : ""}
              </>
            ) : (
              <>
                <strong>{names[model] ?? model}</strong>
                <br />
                {item.installed ? "Installato" : "Pesi"} · {size(item.size)} · Hugging Face /{" "}
                {
                  new URL(
                    model === "gemma-vision" ? catalog.vision!.url : catalog.models[model].url,
                  ).pathname.split("/")[1]
                }
                <br />
                Motore e OCR · GitHub /{" "}
                {catalog.common.map((a) => new URL(a.url).pathname.split("/")[1]).join(", ")} ·{" "}
                {size(catalog.common.reduce((n, a) => n + a.size, 0))}
              </>
            )}
            <br />
            Spazio richiesto {size(item.needed)} · libero {size(catalog.free)}
          </div>
        </Row>
      )}
      <Row>
        <ButtonItem
          layout="below"
          onClick={() => void action()}
          disabled={!!pending || (!busy && (!item || item.needed > catalog.free))}
          description={
            error ||
            catalog.message ||
            (item && item.needed > catalog.free
              ? "Spazio insufficiente"
              : "Scarica solo i file mancanti o danneggiati.")
          }
        >
          {busy
            ? "Annulla · " + Math.floor(catalog.progress * 100) + "%"
            : item?.installed
              ? "Verifica e ripara"
              : "Scarica e installa"}
        </ButtonItem>
      </Row>
    </>
  );
}
