import assert from "node:assert/strict";
import { test } from "node:test";
import { canStart, editRule } from "../src/preferences.ts";

// Frozen, so an edit that changes the caller's rules throws.
const RULES = Object.freeze({ Guild: "Guild", "Guild Master": "Capogilda" });

test("a new rule imposes its translation or keeps the original", () => {
  assert.deepEqual(editRule(RULES, null, "Guildhall", "Sede"), { ...RULES, Guildhall: "Sede" });
  assert.deepEqual(editRule(RULES, null, "Guildhall", null), { ...RULES, Guildhall: "Guildhall" });
});

test("editing a rule replaces its translation and leaves the others", () => {
  assert.deepEqual(editRule(RULES, "Guild", "Guild", "Gilda"), { ...RULES, Guild: "Gilda" });
  assert.deepEqual(editRule(RULES, "Guild Master", "Guild Master", null), {
    ...RULES,
    "Guild Master": "Guild Master",
  });
});

test("renaming a rule removes the previous term", () => {
  assert.deepEqual(editRule(RULES, "Guild Master", "Guild Leader", "Capogilda"), {
    Guild: "Guild",
    "Guild Leader": "Capogilda",
  });
});

test("a rule can be renamed to a different case of its own term", () => {
  assert.deepEqual(editRule(RULES, "Guild", "GUILD", null), {
    GUILD: "GUILD",
    "Guild Master": "Capogilda",
  });
});

test("redundant spaces are removed as in the saved glossary", () => {
  assert.deepEqual(editRule({}, null, "  Guild   Master ", " Capo  gilda "), {
    "Guild Master": "Capo gilda",
  });
  assert.deepEqual(editRule({}, null, "  Guild   Master ", null), {
    "Guild Master": "Guild Master",
  });
});

test("a term that differs from another rule only by case or spaces is refused", () => {
  const conflicts = [
    [null, "Guild"],
    [null, "  guild  MASTER "],
    ["Guild", "guild  master"],
  ];
  for (const [previous, term] of conflicts) {
    assert.throws(
      () => editRule(RULES, previous, term, "Altro"),
      Error,
      `${previous} -> "${term}"`,
    );
  }
});

test("a blank term or translation is refused", () => {
  const blanks = [
    ["", "Gilda"],
    ["  ", null],
    ["Guildhall", ""],
    ["Guildhall", "  "],
  ];
  for (const [term, value] of blanks) {
    assert.throws(() => editRule(RULES, null, term, value), Error, `"${term}" -> "${value}"`);
  }
});

test("a session can start only with an installed model and no download running", () => {
  const models = { "hy-mt3": { installed: true }, qwen3: { installed: false } };
  const cases = [
    ["", "hy-mt3", true],
    ["", "qwen3", false],
    ["", "unknown", false],
    ["qwen3", "hy-mt3", false],
  ];
  for (const [busy, model, expected] of cases) {
    assert.equal(canStart({ busy, models }, model), expected, `busy "${busy}", model ${model}`);
  }
});
