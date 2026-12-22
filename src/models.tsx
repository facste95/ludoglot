import { call } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useState } from "react";

type Artifact = { name: string; url: string; size: number };
export type Catalog = {
  sources: Record<string, string>;
  targets: Record<string, string>;
  models: Record<string, Artifact & { installed: boolean; needed: number }>;
  busy: string;
  message: string;
  progress: number;
  common: Artifact[];
  free: number;
};

const names: Record<string, string> = {
  "hy-mt3": "Hy-MT3 1.8B",
  qwen3: "Qwen3 0.6B",
  "gemma4-e2b": "Gemma 4 E2B · sperimentale",
};
const size = (n: number) => Math.ceil(n / 1e6) + " MB";

export function useCatalog(visible: boolean) {
  const [catalog, set] = useState<Catalog>();
  const [failure, error] = useState("");
  const [revision, update] = useState(0);
  useEffect(() => {
    if (!visible) return;
    let stale = false;
    let timer: ReturnType<typeof setTimeout>;
    async function read() {
      try {
        const next = await call<[], Catalog>("catalog");
        if (stale) return;
        set(next);
        error("");
        if (next.busy) timer = setTimeout(read, 500);
      } catch {
        if (!stale) {
          set(undefined);
          error("Catalogo non disponibile. Riapri il menu.");
        }
      }
    }
    void read();
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [visible, revision]);
  return { catalog, failure, refresh: () => update((n) => n + 1) };
}

type Props = {
  catalog: Catalog;
  model: string;
  change: (model: string) => void;
  refresh: () => void;
};
export function Models({ catalog, model, change, refresh }: Props) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const item = catalog.models[model];
  const busy = catalog.busy;
  async function action() {
    setPending(true);
    try {
      const ok = busy
        ? await call<[], boolean>("cancel_install")
        : await call<[string], boolean>("install", model);
      setError(ok ? "" : "Comando non disponibile.");
    } catch {
      setError("Controlla la connessione a Decky.");
    } finally {
      refresh();
      setPending(false);
    }
  }
  return (
    <>
      <Row>
        <DropdownItem
          label="Modello locale"
          disabled={pending || !!busy}
          selectedOption={model}
          rgOptions={Object.entries(catalog.models).map(([id, m]) => ({
            data: id,
            label: (names[id] || m.name) + (m.installed ? " ✓" : ""),
          }))}
          onChange={(choice) => change(choice.data)}
        />
      </Row>
      {item && (
        <Row>
          <div
            style={{
              fontSize: "0.86em",
              lineHeight: 1.45,
              overflowWrap: "anywhere",
            }}
          >
            {item.installed ? "Installato" : "Pesi"} · {size(item.size)} · Hugging Face /{" "}
            {new URL(item.url).pathname.split("/")[1]}
            <br />
            Motore e OCR · GitHub / ggml-org, DanielMYT, tesseract-ocr ·{" "}
            {size(catalog.common.reduce((n, a) => n + a.size, 0))}
            <br />
            Spazio richiesto {size(item.needed)} · libero {size(catalog.free)}
          </div>
        </Row>
      )}
      <Row>
        <ButtonItem
          layout="below"
          onClick={() => void action()}
          disabled={pending || (!busy && (!item || item.needed > catalog.free))}
          description={
            error ||
            catalog.message ||
            (item?.needed > catalog.free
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
