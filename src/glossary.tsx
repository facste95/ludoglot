import { ButtonItem, PanelSectionRow as Row, TextField, ToggleField } from "@decky/ui";
import { useState } from "react";
import { languageName } from "./languages";
import { editRule, type Rules } from "./preferences";
import { rpc } from "./rpc";
import { Select } from "./select";
import { currentGame } from "./steam";
import { Card } from "./theme";

const groups = ["mine", "model", "proposals"] as const;
type Group = (typeof groups)[number];

type Props = {
  automatic?: string[];
  gameId?: number;
  picks?: Rules;
  id: number;
  source: string;
  target: string;
  initial: Rules;
  onSave: () => void;
  onSaved: (rules: Rules, automatic: string[]) => void;
  onAccept: (name: string) => void;
};
export function Glossary({
  id,
  gameId,
  picks,
  source,
  target,
  initial,
  automatic,
  onSave,
  onSaved,
  onAccept,
}: Props) {
  const [learned, setLearned] = useState(automatic ?? []);
  const [group, setGroup] = useState<Group>("mine");
  const [rules, setRules] = useState(initial);
  const [previous, setPrevious] = useState("");
  const [term, setTerm] = useState("");
  const [keep, setKeep] = useState(true);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const known = new Set(Object.keys(rules).map((k) => k.toLowerCase()));
  const names = Object.keys(rules).sort();
  const lists = {
    mine: names.filter((k) => !learned.includes(k)),
    model: names.filter((k) => learned.includes(k)),
    proposals: Object.keys(picks ?? {})
      .filter((k) => !known.has(k.toLowerCase()))
      .sort(),
  };
  const labels = { mine: "My rules", model: "Added by the model", proposals: "Suggestions" };
  const groupLabel = (key: Group) => `${labels[key]} · ${lists[key].length}`;
  function choose(name: string, list = group) {
    const translation = list === "proposals" ? picks?.[name] : rules[name];
    setGroup(list);
    setPrevious(name);
    setTerm(name);
    setKeep(!name || name === translation);
    setValue(translation ?? "");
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
        setMessage(error instanceof Error ? error.message : "Check the rule.");
        return;
      }
    }
    onSave();
    setBusy(true);
    try {
      const remaining = learned.filter((name) => name !== previous);
      if (!(await rpc("save_rules", id, target, next, remaining, source))) throw Error();
      // A manually entered rule can also accept a pending proposal.
      const saved = new Set([previous, ...Object.keys(next)].map((k) => k.toLowerCase()));
      for (const key of Object.keys(picks ?? {})) {
        if (saved.has(key.toLowerCase())) onAccept(key);
      }
      onSaved(next, remaining);
      setLearned(remaining);
      setRules(next);
      choose("", "mine");
      setMessage(remove ? "Rule deleted" : "Rule saved");
    } catch {
      setMessage("Could not save. Check the entries and the limit of 100 rules.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title={`Glossary · ${languageName(source)} → ${languageName(target)}`}>
      <Row>
        <Select
          label="List"
          description={groups
            .filter((key) => key !== group && lists[key].length > 0)
            .map(groupLabel)
            .join("   /   ")}
          disabled={busy}
          selectedOption={group}
          rgOptions={groups
            .filter((key) => key === "mine" || lists[key].length > 0)
            .map((key) => ({ data: key, label: groupLabel(key) }))}
          onChange={({ data }: { data: Group }) =>
            choose(data === "mine" ? "" : lists[data][0], data)
          }
        />
      </Row>
      <Row>
        <Select
          label="Rule"
          disabled={busy}
          selectedOption={previous}
          rgOptions={[
            ...(group === "mine" ? [{ data: "", label: "New entry" }] : []),
            ...lists[group].map((key) => ({ data: key, label: key })),
          ]}
          onChange={(choice) => choose(choice.data)}
        />
      </Row>
      <Row>
        <TextField
          label={`${languageName(source)} text`}
          disabled={busy}
          value={term}
          onChange={(e) => setTerm(e.target.value)}
        />
      </Row>
      <Row>
        <ToggleField label="Keep original" disabled={busy} checked={keep} onChange={setKeep} />
      </Row>
      {!keep && (
        <Row>
          <TextField
            label="Fixed translation"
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
          {group === "mine" ? "Save rule" : "Save as my rule"}
        </ButtonItem>
      </Row>
      {previous && group !== "proposals" && (
        <Row>
          <ButtonItem layout="below" disabled={busy} onClick={() => void save(true)}>
            Delete rule
          </ButtonItem>
        </Row>
      )}
    </Card>
  );
}
