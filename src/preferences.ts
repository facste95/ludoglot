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
    throw Error("Use 1 to 160 characters per field.");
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
    throw Error("A rule already exists for this term.");
  return { ...remaining, [name]: value === null ? name : clean(value) };
}

type Pair = { source: string; target: string };
/** A game is never translated into its own language: choosing the same one swaps the two. */
export function pair(now: Pair, next: Partial<Pair>): Partial<Pair> {
  const { source, target } = { ...now, ...next };
  if (source !== target) return next;
  return next.source ? { source, target: now.source } : { source: now.target, target };
}
