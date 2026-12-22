import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow as Row, TextField } from "@decky/ui";
import { useEffect, useState } from "react";
import { choice, connectionOk, providers, type Choice } from "./ai";
import { rpc } from "./rpc";
import { names, type Catalog } from "./models";

type Props = {
  analysis?: boolean;
  value: Choice;
  change: (value: Choice) => void;
  catalog: Catalog;
  local: string;
};

export function Provider({ analysis, value, change, catalog, local }: Props) {
  const options = Object.entries(providers).filter(([id]) => analysis || id !== "off");
  const select = (provider: string) => {
    const model = analysis && local === "hy-mt3" ? "qwen3" : local;
    change(choice(provider, provider === "local" ? model : ""));
  };
  const localOptions = Object.keys(catalog.models).filter((id) => !analysis || id !== "hy-mt3");
  return (
    <PanelSection title={analysis ? "Analisi del contesto" : "Traduzione"}>
      <Row>
        <DropdownItem
          label="Provider"
          selectedOption={value.provider}
          rgOptions={options.map(([data, label]) => ({ data, label }))}
          onChange={(o) => select(o.data)}
        />
      </Row>
      {value.provider === "local" && analysis && (
        <Row>
          <DropdownItem
            label="Modello di analisi"
            selectedOption={value.model}
            rgOptions={localOptions.map((data) => ({ data, label: names[data] }))}
            onChange={(o) => change({ ...value, model: o.data })}
          />
        </Row>
      )}
      {!["off", "local"].includes(value.provider) && (
        <Connection key={value.provider} value={value} change={change} />
      )}
    </PanelSection>
  );
}

function Connection({ value, change }: Pick<Props, "value" | "change">) {
  const [models, setModels] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [request, setRequest] = useState(false);
  useEffect(() => {
    setModels([]);
    setMessage("");
  }, [value.token, value.base]);
  useEffect(() => {
    if (!request) return;
    let stale = false;
    setBusy(true);
    void rpc("list_models", value)
      .then((list) => {
        if (stale) return;
        setModels(list);
        setMessage(list.length ? "" : "Nessun modello. Verifica l’accesso o inserisci l’ID.");
      })
      .catch(() => {
        if (!stale) setMessage("Elenco non disponibile. Inserisci l’ID.");
      })
      .finally(() => {
        if (!stale) {
          setBusy(false);
          setRequest(false);
        }
      });
    return () => {
      stale = true;
    };
  }, [request, value]);
  const custom = value.provider === "compatible";
  return (
    <>
      {custom && (
        <Row>
          <TextField
            label="Indirizzo API"
            disabled={busy}
            placeholder="http://192.168.1.20:11434/v1"
            description="HTTP solo in rete locale senza token. Usa HTTPS per cifrare il testo."
            value={value.base}
            onChange={(e) => change({ ...value, base: e.target.value.trim(), token: "", model: "" })}
          />
        </Row>
      )}
      <Row>
        <TextField
          label={custom ? "Token facoltativo" : "Chiave API"}
          bIsPassword
          disabled={busy}
          bShowCopyAction={false}
          bShowClearAction
          description="Solo in memoria. Svuota il campo per rimuoverla."
          value={value.token}
          onChange={(e) => change({ ...value, token: e.target.value.trim() })}
        />
      </Row>
      <Row>
        <ButtonItem
          layout="below"
          description={message || "Contatta il provider senza inviare dialoghi."}
          disabled={busy || !connectionOk(value)}
          onClick={() => setRequest(true)}
        >
          {busy ? "Caricamento…" : "Carica modelli"}
        </ButtonItem>
      </Row>
      {models.length > 0 && (
        <Row>
          <DropdownItem
            label="Modello"
            disabled={busy}
            selectedOption={value.model}
            rgOptions={models.map((data) => ({ data, label: data }))}
            onChange={(o) => change({ ...value, model: o.data })}
          />
        </Row>
      )}
      <Row>
        <TextField
          label="ID modello"
          placeholder="Scegli dall’elenco o scrivi l’ID"
          disabled={busy}
          value={value.model}
          onChange={(e) => change({ ...value, model: e.target.value.trim() })}
        />
      </Row>
    </>
  );
}
