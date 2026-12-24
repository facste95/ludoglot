import { ButtonItem, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useState } from "react";
import { localNames } from "./ai";
import { rpc } from "./rpc";

type Artifact = { present?: boolean; name: string; url: string; size: number };
export type Catalog = {
  profiles?: number[];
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
  "ocr-only": "English OCR",
  ...localNames,
};
const size = (n: number) => (n < 1e9 ? `${Math.ceil(n / 1e6)} MB` : `${(n / 1e9).toFixed(1)} GB`);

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
          setFailure("Reconnecting to catalog…");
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
  refresh: () => void;
};
export function Models({ catalog, model, refresh }: Props) {
  const [pending, setPending] = useState<"sending" | "refresh" | null>(null);
  const [error, setError] = useState("");
  const [confirm, setConfirm] = useState("");
  const ocrOnly = model === "ocr-only";
  const artifact = catalog.models[model];
  const item = ocrOnly ? catalog.ocr : artifact;
  const busy = catalog.busy;
  useEffect(() => {
    setPending((state) => (state === "refresh" ? null : state));
    if (catalog.busy) setError("");
  }, [catalog]);
  async function action(remove = false) {
    if (pending) return;
    setPending("sending");
    try {
      setConfirm("");
      const ok = remove
        ? await rpc("uninstall", model)
        : busy
          ? await rpc("cancel_install")
          : await rpc("install", model);
      setError(ok ? "" : "Command unavailable.");
    } catch {
      setError("Check the connection to Decky.");
    } finally {
      setPending("refresh");
      refresh();
    }
  }
  const summary = !item
    ? ""
    : item.installed
      ? `Installed · ${size(item.size)}`
      : item.needed > catalog.free
        ? `Not enough space · ${size(item.needed)} needed, ${size(catalog.free)} free`
        : `${size(item.needed)} needed · ${size(catalog.free)} free`;
  return (
    <>
      <Row>
        <ButtonItem
          layout="below"
          onClick={() => void action()}
          disabled={!!pending || (!busy && (!item || item.needed > catalog.free))}
          description={
            error || (catalog.message === "Installation complete" ? "" : catalog.message) || summary
          }
        >
          {busy
            ? `Cancel · ${Math.floor(catalog.progress * 100)}%`
            : item?.installed
              ? "Verify and repair"
              : "Download and install"}
        </ButtonItem>
      </Row>
      {item && "present" in item && item.present && !busy && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={!!pending}
            onClick={() => (confirm === model ? void action(true) : setConfirm(model))}
          >
            {confirm === model ? `Confirm removal · ${names[model]}` : "Remove model"}
          </ButtonItem>
        </Row>
      )}
      {confirm === model && (
        <Row>
          <ButtonItem layout="below" onClick={() => setConfirm("")}>
            Cancel removal
          </ButtonItem>
        </Row>
      )}
    </>
  );
}
