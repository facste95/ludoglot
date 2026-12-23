import assert from "node:assert/strict";
import { test } from "node:test";
import { fitLabel, overlayPosition, subtitlePages } from "../src/display.ts";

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

// Enough of an element to measure text whose height grows with the font size.
const label = (characters) => ({
  style: {},
  clientWidth: 300,
  scrollWidth: 300,
  get clientHeight() {
    return Number.parseFloat(this.style.height);
  },
  get scrollHeight() {
    const size = Number.parseFloat(this.style.fontSize);
    const lines = Math.ceil((characters * size * 0.5) / 300);
    return Math.max(this.clientHeight, lines * size);
  },
});

test("a label grows into the free space before its text gets smaller", () => {
  const place = { height: 0.05, line: 0.025, rows: 2, room: 0.2 };
  const short = label(20);
  fitLabel(short, 800, place);
  assert.deepEqual(short.style, { fontSize: "18px", height: "40px" });
  const long = label(200);
  fitLabel(long, 800, place);
  assert.deepEqual(long.style, { fontSize: "18px", height: "108px" });
  const entry = label(38);
  fitLabel(entry, 800, { height: 0.02, line: 0.025, room: 0.2 });
  assert.deepEqual(entry.style, { fontSize: "15px", height: "16px" });
  const huge = label(5000);
  fitLabel(huge, 800, place);
  assert.deepEqual(huge.style, { fontSize: "11px", height: "160px" });
});

test("a chosen text size replaces the size of the original text", () => {
  const node = label(20);
  fitLabel(node, 1600, { height: 0.05, line: 0.025, size: 20 });
  assert.equal(node.style.fontSize, "40px");
});
