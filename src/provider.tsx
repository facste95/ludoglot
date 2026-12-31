import { ButtonItem, PanelSectionRow as Row, TextField, ToggleField } from "@decky/ui";
import { useEffect, useState } from "react";
import { type Choice, connectionOk, isGoogle, providers } from "./ai";
import { rpc } from "./rpc";
import { Select } from "./select";
import { Card } from "./theme";

export const hasEffort = (value: Choice) =>
  ["codex", "claude-code", "claude", "openai"].includes(value.provider);

type Props = {
  advanced: boolean;
  setAdvanced?: (on: boolean) => void;
  analysis?: boolean;
  value: Choice;
  change: (value: Choice) => void;
  /** The last change of the key could not be saved. */
  unsaved: boolean;
};

/** The field of Steam gives these to its input. Its own option for passwords no longer hides them. */
const secret = { type: "password", bShowCopyAction: false, bShowClearAction: true };
const keyNote = (unsaved: boolean) =>
  unsaved
    ? "Could not save the key. It lasts until the plugin restarts."
    : "Saved on this Deck, unencrypted, in a file only your user can open. Clear the field to remove it.";

export function Provider({ advanced, setAdvanced, analysis, value, change, unsaved }: Props) {
  if (
    ["local", "off", "joint"].includes(value.provider) ||
    !Object.keys(providers).includes(value.provider)
  )
    return null;
  return (
    <Card title={analysis ? "Context settings" : "Translation settings"}>
      {value.provider === "google" && (
        <Row>
          <TextField
            label="Cloud Translation API key"
            {...secret}
            description={`${keyNote(unsaved)} Google charges by character.`}
            value={value.token}
            onChange={(e) => change({ ...value, token: e.target.value.trim() })}
          />
        </Row>
      )}
      {value.provider === "google-free" && (
        <Row>
          <div>
            No key and no account. The text of the game goes to Google. This service is unofficial:
            it may be slow, refuse requests or stop at any time.
          </div>
        </Row>
      )}
      {setAdvanced && hasEffort(value) && (
        <Row>
          <ToggleField label="Advanced" checked={advanced} onChange={setAdvanced} />
        </Row>
      )}
      {!isGoogle(value.provider) && (
        <Connection
          advanced={advanced}
          key={value.provider}
          value={value}
          change={change}
          unsaved={unsaved}
        />
      )}
    </Card>
  );
}

function Connection({
  advanced,
  value,
  change,
  unsaved,
}: Pick<Props, "advanced" | "value" | "change" | "unsaved">) {
  const [models, setModels] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [request, setRequest] = useState(false);
  useEffect(() => {
    setModels([]);
    setMessage("");
  }, [value.token, value.base]);
  const { provider, model, effort, base, token } = value;
  useEffect(() => {
    if (!request) return;
    let stale = false;
    setBusy(true);
    void rpc("list_models", { provider, model, effort, base, token })
      .then((list) => {
        if (stale) return;
        setModels(list);
        setMessage(list.length ? "" : "No models available. Check access or enter a model ID.");
      })
      .catch(() => {
        if (!stale) setMessage("List unavailable. Enter a model ID.");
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
  }, [request, provider, model, effort, base, token]);
  const cli = ["codex", "claude-code"].includes(value.provider);
  const custom = value.provider === "compatible";
  const extraEfforts = (id: string) =>
    (provider === "openai" && id === "gpt-6-luna") ||
    (provider === "claude" && id === "claude-haiku-5-5");
  const levels = ["", "low", "medium", "high", "xhigh"];
  if (extraEfforts(model)) {
    levels.splice(1, 0, "none");
    levels.push("max");
  }
  // These models reason unless they are told not to, and a page then takes three times as long.
  const quick = (id: string) => (extraEfforts(id) ? effort || "none" : effort);
  const selectModel = (id: string) =>
    change({
      ...value,
      model: id,
      effort: !extraEfforts(id) && (effort === "none" || effort === "max") ? "" : quick(id),
    });
  return (
    <>
      {custom && (
        <Row>
          <TextField
            label="API endpoint"
            disabled={busy}
            placeholder="http://192.168.1.20:11434/v1"
            description="HTTP is only available on a local network without a token. Use HTTPS to encrypt the text."
            value={value.base}
            onChange={(e) =>
              change({
                ...value,
                base: e.target.value.trim(),
                token: "",
                model: "",
              })
            }
          />
        </Row>
      )}
      {advanced && hasEffort(value) && (
        <Row>
          <Select
            label="Reasoning effort"
            selectedOption={value.effort || ""}
            rgOptions={levels.map((data) => ({
              data,
              label: data || "Default",
            }))}
            onChange={(o) => change({ ...value, effort: o.data })}
          />
        </Row>
      )}
      {!cli && (
        <Row>
          <TextField
            label={custom ? "Optional token" : "API key"}
            {...secret}
            disabled={busy}
            description={keyNote(unsaved)}
            value={value.token}
            onChange={(e) => change({ ...value, token: e.target.value.trim() })}
          />
        </Row>
      )}
      <Row>
        <ButtonItem
          layout="below"
          description={
            message ||
            (cli
              ? "Install the CLI and sign in first. Requests use the network and your account quota."
              : "Contacts the service without sending dialogue.")
          }
          disabled={busy || !connectionOk(value)}
          onClick={() => setRequest(true)}
        >
          {busy ? "Loading…" : "Load models"}
        </ButtonItem>
      </Row>
      {models.length > 0 && (
        <Row>
          <Select
            label="Model"
            disabled={busy}
            selectedOption={value.model}
            rgOptions={models.map((data) => ({ data, label: data }))}
            onChange={(o) => selectModel(o.data)}
          />
        </Row>
      )}
      <Row>
        <TextField
          label="Model ID"
          placeholder="Select a model or type its ID"
          disabled={busy}
          value={value.model}
          onChange={(e) => selectModel(e.target.value.trim())}
        />
      </Row>
    </>
  );
}
