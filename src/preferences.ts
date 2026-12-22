export type Rules = Record<string, string>;
type Installed = {
  busy: string;
  models: Record<string, { installed: boolean }>;
};

export function canStart(catalog: Installed, model: string) {
  return !catalog.busy && catalog.models[model]?.installed === true;
}

const FIELD_LIMIT = 160;
function clean(input: string) {
  const value = input.trim().replace(/\s+/gu, " ");
  if (!value || Array.from(value).length > FIELD_LIMIT)
    throw Error("Usa da 1 a 160 caratteri per campo.");
  return value;
}

export function editRule(
  rules: Rules,
  previous: string | null,
  term: string,
  value: string | null,
): Rules {
  const name = clean(term);
  const remaining = { ...rules };
  if (previous !== null) delete remaining[previous];
  if (Object.keys(remaining).some((key) => clean(key).toLowerCase() === name.toLowerCase()))
    throw Error("Esiste già una regola per questo termine.");
  return { ...remaining, [name]: value === null ? name : clean(value) };
}
