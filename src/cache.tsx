import { ButtonItem, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useState } from "react";
import { type Cache, rpc } from "./rpc";
import { Select } from "./select";
import { Card } from "./theme";

const limits = [
  { data: 0, label: "Session only" },
  ...[500, 5000, 20000].map((data) => ({ data, label: `${data.toLocaleString("en")} lines` })),
];

/** The translations of a game that stay on the Deck after Stop. */
export function TranslationCache({ id }: { id: number }) {
  const [saved, setSaved] = useState<Cache>();
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(true);
  const [confirm, setConfirm] = useState(false);
  async function apply(limit?: number, clear = false) {
    setBusy(true);
    setConfirm(false);
    try {
      const next = await rpc("cache", id, limit ?? null, clear);
      const { cacheLimit, cacheCount } = next;
      const valid = cacheLimit !== undefined && cacheCount !== undefined;
      if (valid) setSaved({ cacheLimit, cacheCount });
      setFailed(!valid);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }
  // The panel gives every game its own copy of this section.
  useEffect(() => void apply(), []);
  const limit = saved?.cacheLimit ?? 0;
  const count = saved?.cacheCount ?? 0;
  return (
    <Card title="Translation cache">
      <Row>
        <Select
          label="Keep on this Deck"
          description={
            failed
              ? "Saved translations unavailable. Try again."
              : limit
                ? `${count.toLocaleString("en")} saved for this game. Session only erases them.`
                : "Choose a limit to save translated text for this game and reuse it next time."
          }
          disabled={busy}
          selectedOption={limit}
          rgOptions={limits}
          onChange={(o) => void apply(o.data)}
        />
      </Row>
      {count > 0 && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={busy}
            onClick={() => (confirm ? void apply(limit, true) : setConfirm(true))}
          >
            {confirm ? "Confirm: clear every language" : "Clear cache"}
          </ButtonItem>
        </Row>
      )}
      {confirm && (
        <Row>
          <ButtonItem layout="below" onClick={() => setConfirm(false)}>
            Keep translations
          </ButtonItem>
        </Row>
      )}
    </Card>
  );
}
