import assert from "node:assert/strict";
import { test } from "node:test";
import { overlayPosition, subtitlePages } from "../src/display.ts";

const assertPagesFit = (pages, limit) => {
  for (const page of pages) {
    const length = [...page].length;
    assert.ok(length > 0 && length <= limit, `"${page}" has ${length} code points, limit ${limit}`);
  }
};

test("overlay keeps the preferred position unless it covers the OCR band", () => {
  const cases = [
    ["top", "top", "bottom"],
    ["top", "bottom", "bottom"],
    ["middle", "top", "top"],
    ["middle", "bottom", "bottom"],
    ["bottom", "top", "top"],
    ["bottom", "bottom", "top"],
  ];
  for (const [band, preferred, expected] of cases) {
    assert.equal(overlayPosition(band, preferred), expected, `band ${band}, preferred ${preferred}`);
  }
});

test("text of exactly the limit stays on one page", () => {
  assert.deepEqual(subtitlePages("Guild Master", 12), ["Guild Master"]);
});

test("long text is paged between words without losing any", () => {
  const text = "Non aprire quella porta prima che sia tornata la guardia";
  const pages = subtitlePages(text, 20);
  assertPagesFit(pages, 20);
  assert.equal(pages.join(" "), text);
});

test("a word longer than the limit is split without losing characters", () => {
  const pages = subtitlePages("La Donaudampfschifffahrt parte", 10);
  assertPagesFit(pages, 10);
  assert.equal(pages.join("").replaceAll(" ", ""), "LaDonaudampfschifffahrtparte");
});

test("Japanese text without spaces is paged by code point", () => {
  const text = "𠮷野家の扉を開けるな。𩸽を三匹持ってこい!";
  const pages = subtitlePages(text, 5);
  assertPagesFit(pages, 5);
  assert.equal(pages.join(""), text);
  assert.deepEqual(subtitlePages("𠮷𩸽𠮷", 3), ["𠮷𩸽𠮷"]);
});

test("only redundant spaces are removed", () => {
  assert.deepEqual(subtitlePages("  Ehi,   tu!  Fermo... ", 40), ["Ehi, tu! Fermo..."]);
});

test("blank text has no pages", () => {
  assert.deepEqual(subtitlePages("   ", 20), []);
});
