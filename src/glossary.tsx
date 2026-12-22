import { rpc } from "./rpc";
import {
  ButtonItem,
  DropdownItem,
  PanelSection,
  PanelSectionRow as Row,
  TextField,
  ToggleField,
} from "@decky/ui";
import { useState } from "react";
import { editRule, type Rules } from "./preferences";
import { currentGame } from "./steam";

type Props = {
  gameId?: number;
  picks?: Rules;
  id: number;
  target: string;
  initial: Rules;
  onSave: () => void;
};
export function Glossary({ id, gameId, picks, target, initial, onSave }: Props) {
  const [rules, setRules] = useState(initial);
  const [previous, setPrevious] = useState("");
  const [term, setTerm] = useState("");
  const [keep, setKeep] = useState(true);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  function choose(name: string) {
    setPrevious(name);
    setTerm(name);
    setKeep(!name || name === rules[name]);
    setValue(name ? rules[name] : "");
    setMessage("");
  }
  async function save(remove: boolean) {
    if (busy || (gameId ?? id) !== currentGame().id) return;
    let next = { ...rules };
    if (remove) delete next[previous];
    else {
      try {
        next = editRule(rules, previous || null, term, keep ? null : value);
      } catch (error) {
        setMessage(error instanceof Error ? error.message : "Controlla la regola.");
        return;
      }
    }
    onSave();
    setBusy(true);
    try {
      if (!(await rpc("save_rules", id, target, next))) throw Error();
      setRules(next);
      choose("");
      setMessage(remove ? "Regola eliminata" : "Regola salvata");
    } catch {
      setMessage("Salvataggio non riuscito. Controlla le voci e il limite di 100 regole.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <PanelSection title={"Glossario · " + target.toUpperCase()}>
      {Object.entries(picks ?? {})
        .filter(([k]) => !Object.keys(rules).includes(k))
        .map(([k, v]) => (
          <Row key={k}>
            <ButtonItem
              onClick={() => {
                setPrevious("");
                setTerm(k);
                setValue(v);
                setKeep(k === v);
              }}
            >
              Proposta · {k} → {v}
            </ButtonItem>
          </Row>
        ))}
      <Row>
        <DropdownItem
          label="Regola"
          disabled={busy}
          selectedOption={previous}
          rgOptions={[
            { data: "", label: "Nuova voce" },
            ...Object.keys(rules).map((key) => ({ data: key, label: key })),
          ]}
          onChange={(choice) => choose(choice.data)}
        />
      </Row>
      <Row>
        <TextField
          label="Testo inglese"
          disabled={busy}
          value={term}
          onChange={(e) => setTerm(e.target.value)}
        />
      </Row>
      <Row>
        <ToggleField label="Conserva originale" disabled={busy} checked={keep} onChange={setKeep} />
      </Row>
      {!keep && (
        <Row>
          <TextField
            label="Traduzione fissa"
            disabled={busy}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </Row>
      )}
      <Row>
        <ButtonItem
          layout="below"
          description={message}
          disabled={busy || !term.trim()}
          onClick={() => void save(false)}
        >
          Salva regola
        </ButtonItem>
      </Row>
      {previous && (
        <Row>
          <ButtonItem layout="below" disabled={busy} onClick={() => void save(true)}>
            Elimina regola
          </ButtonItem>
        </Row>
      )}
    </PanelSection>
  );
}
