import assert from "node:assert/strict";
import { test } from "node:test";
import { inflateSync } from "node:zlib";
import {
  fitLabel,
  labelColumns,
  labelLook,
  overlayPosition,
  placePanel,
  subtitlePages,
  widened,
} from "../src/display.ts";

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
    assert.equal(
      overlayPosition(band, preferred),
      expected,
      `band ${band}, preferred ${preferred}`,
    );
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

test("the text is as wide as the original, without getting taller or too small", () => {
  const size = (em, chosen) => {
    const node = label(5);
    fitLabel(node, 800, { height: 0.05, line: 0.025, em, size: chosen }, 1280);
    return Number.parseFloat(node.style.fontSize);
  };
  assert.equal(size(undefined), 18);
  assert.equal(size(15 / 1280), 15);
  assert.equal(size(40 / 1280), 18);
  assert.equal(size(5 / 1280), 12.6);
  assert.equal(size(15 / 1280, 20), 20);
});

test("a chosen text size replaces the size of the original text", () => {
  const node = label(20);
  fitLabel(node, 1600, { height: 0.05, line: 0.025, size: 20 });
  assert.equal(node.style.fontSize, "40px");
});

test("panel blocks share a scale, retain free gaps and move up to fit", async () => {
  const { placePanel } = await import("../src/display.ts");
  const blocks = [
    { box: [0, 0, 1, 0.05], style: { size: 20 } },
    { box: [0, 0.08, 1, 0.025], style: { size: 16 } },
  ];
  const panel = { box: [0, 0, 1, 0.105], room: 0.125 };
  const fit = (rows) =>
    placePanel(panel, blocks, 800, true, (sizes) => sizes.map((v, i) => v * rows[i]));
  assert.deepEqual(
    fit([2, 1]).items.map((v) => v.top),
    [0, 64],
  );
  const inside = fit([3.5, 1]);
  assert.equal(inside.items[1].top, 64);
  assert.ok(inside.items[0].size < 20 && inside.items[0].size >= 16);
  const pushed = fit([4.5, 1]);
  assert.equal(pushed.items[1].top, 72);
  assert.equal(pushed.height, 84.8);
  const up = fit([2, 3]);
  assert.ok(up.items[1].top < 64 && up.items[1].top + up.items[1].height === 100);
  const shrunk = fit([4, 3]);
  const [a, b] = shrunk.items;
  assert.ok(a.size < 20 && b.size >= 11);
  assert.equal(a.size / b.size, 20 / 16);
  assert.ok(a.height <= b.top && b.height + b.top <= 100);
  const huge = fit([30, 2]);
  assert.equal(huge.items[0].size / huge.items[1].size, 20 / 16);
  assert.ok(huge.items[0].height < 30 * 11);
  assert.ok(huge.items[0].height <= huge.items[1].top);
});

test("incomplete panels never cover an untranslated middle block", async () => {
  const { placePanel } = await import("../src/display.ts");
  const blocks = [
    { box: [0, 0.1, 1, 0.05], room: 0.075 },
    { box: [0, 0.3, 1, 0.05], room: 0.1 },
  ];
  const panel = { box: [0, 0.1, 1, 0.25], room: 0.3 };
  const result = placePanel(panel, blocks, 800, false, () => [120, 20]);
  assert.ok(result.items[0].height <= 60);
  assert.deepEqual(result.background, [
    [0, 60],
    [160, 200],
  ]);
  assert.deepEqual(placePanel(panel, [], 800, false, () => []).background, []);
});

test("a longer label takes the free space beside it and never covers its neighbours", () => {
  const wide = (needed, align) => {
    const { left, width } = widened(100, 40, needed, [90, 200], align);
    return [left, left + width];
  };
  assert.deepEqual(wide(30, "left"), [100, 140]);
  assert.deepEqual(wide(80, "left"), [100, 180]);
  assert.deepEqual(wide(80, "right"), [90, 140]);
  assert.deepEqual(wide(80, "center"), [90, 170]);
  assert.deepEqual(wide(500, undefined), [90, 200]);
});

test("a readable colour of the game stays as it is", () => {
  assert.equal(labelLook({ color: "#ca3f1a", background: "#131211" }).color, "#ca3f1a");
  assert.equal(labelLook({ color: "#202020", background: "#131211" }).color, "#fff");
});

test("reading time follows visible content and remains bounded", async () => {
  const { readingTime } = await import("../src/display.ts");
  assert.equal(readingTime(0), 3500);
  assert.equal(readingTime(170), 10000);
  assert.equal(readingTime(2000), 18000);
});

test("only overflowing labels advance, in whole lines, through the last line and back", async () => {
  const { scrollPage } = await import("../src/display.ts");
  assert.deepEqual(scrollPage(80, 80, 12, 340, 5000), { top: 0, delay: 0 });
  assert.deepEqual(scrollPage(0, 100, 12, 340, 5000), { top: 0, delay: 0 });
  const page = (ms) => scrollPage(80, 200, 12, 425, ms);
  assert.deepEqual(page(0), { top: 0, delay: 10000 });
  assert.deepEqual(page(9999), { top: 0, delay: 1 });
  assert.equal(page(10000).top, 72);
  assert.equal(page(20000).top, 120);
  assert.equal(page(30000).top, 0);
});

test("Deck font limits follow the CSS viewport, including panels", () => {
  const scale = 534 / 800;
  const size = (line, count) => fitLabel(label(count), 534, { height: 0.1, line });
  assert.equal(size(0.01, 4), 12 * scale);
  assert.equal(size(0.2, 4), 36 * scale);
  assert.equal(size(0.02, 5000), (11 * 534) / 800);
  const box = [0, 0, 0.5, 0.1];
  const panel = placePanel({ box, room: 0.1 }, [{ box }], 534, true, () => [500]);
  assert.equal(panel.items[0].size, (11 * 534) / 800);
  assert.match(labelLook({ font: "sans" }).fontFamily, /Motiva Sans.*Arial.*sans-serif/);
});

test("menu labels share sizes along a common edge and respect explicit alignment", () => {
  const blocks = [
    { box: [0.3, 0.1, 0.2, 0.016] },
    { box: [0.4, 0.2, 0.101, 0.015] },
    { box: [0.6, 0.1, 0.05, 0.016] },
    { box: [0.6, 0.2, 0.1, 0.016] },
    { box: [0.6, 0.3, 0.08, 0.04] },
    { box: [0.6, 0.4, 0.12, 0.016], style: { align: "center" } },
    { box: [0.1, 0.5, 0.12, 0.016] },
  ];
  const columns = labelColumns(blocks);
  assert.deepEqual(
    columns.map((c) => c.align),
    ["right", "right", "left", "left", "left", "center", undefined],
  );
  assert.deepEqual(
    columns.map((c) => c.column),
    [0, 0, 2, 2, 4, 5, 6],
  );
});

test("only split a word if it still overflows at the minimum", () => {
  const word = (limit) => ({
    ...label(1),
    get scrollWidth() {
      return Number.parseFloat(this.style.fontSize) > limit ? 320 : 290;
    },
    clientHeight: 30,
    scrollHeight: 30,
  });
  const short = word(13);
  fitLabel(short, 800, { height: 0.03 });
  assert.equal(short.style.overflowWrap, undefined);
  const long = word(10);
  fitLabel(long, 800, { height: 0.03 });
  assert.equal(long.style.fontSize, "11px");
  assert.equal(long.style.overflowWrap, "anywhere");
});

// Read the pixels independently of the encoder. BMP stores BGR rows with 4-byte alignment.
function bmpPixels(data) {
  assert.equal(data.toString("ascii", 0, 2), "BM");
  assert.equal(data.readInt32LE(18), 6);
  const height = data.readInt32LE(22);
  assert.equal(Math.abs(height), 2);
  const bytes = data.readUInt16LE(28) / 8;
  assert.ok(bytes === 3 || bytes === 4);
  const stride = Math.ceil((6 * bytes) / 4) * 4;
  return Array.from({ length: 12 }, (_, i) => {
    const row = Math.floor(i / 6);
    const start = data.readUInt32LE(10) + (height > 0 ? 1 - row : row) * stride + (i % 6) * bytes;
    return Buffer.from(data.subarray(start, start + 3))
      .reverse()
      .toString("hex");
  });
}

// Undo each PNG scanline's filter, including Paeth's nearest neighbour prediction.
function pngPixels(data) {
  assert.equal(data.readUInt32BE(0), 0x89504e47);
  assert.equal(data.readUInt32BE(16), 6);
  assert.equal(data.readUInt32BE(20), 2);
  assert.equal(data[24], 8);
  assert.ok(data[25] === 2 || data[25] === 6);
  const bytes = data[25] === 2 ? 3 : 4;
  const chunks = [];
  for (let pos = 8; pos < data.length; ) {
    const size = data.readUInt32BE(pos);
    if (data.toString("ascii", pos + 4, pos + 8) === "IDAT")
      chunks.push(data.subarray(pos + 8, pos + 8 + size));
    pos += 12 + size;
  }
  const raw = inflateSync(Buffer.concat(chunks));
  const stride = 6 * bytes;
  assert.equal(raw.length, 2 * (stride + 1));
  const rgb = Buffer.alloc(2 * stride);
  for (let i = 0; i < rgb.length; i++) {
    const row = Math.floor(i / stride);
    const left = i % stride < bytes ? 0 : rgb[i - bytes];
    const above = rgb[i - stride] ?? 0;
    const corner = i % stride < bytes ? 0 : (rgb[i - stride - bytes] ?? 0);
    const p = left + above - corner;
    const nearest = [left, above, corner].sort((a, b) => Math.abs(p - a) - Math.abs(p - b))[0];
    const filter = raw[row * (stride + 1)];
    assert.ok(filter <= 4);
    rgb[i] = raw[i + row + 1] + [0, left, above, Math.floor((left + above) / 2), nearest][filter];
  }
  return Array.from({ length: 12 }, (_, i) => {
    if (bytes === 4) assert.equal(rgb[i * bytes + 3], 255);
    return rgb.toString("hex", i * bytes, i * bytes + 3);
  });
}

test("a complete shade grid stretches over the flat label with a soft edge", () => {
  const style = { background: "#142536", color: "#ffffff", font: "mono", align: "right" };
  const shades = [
    "#112233",
    "#284466",
    "#446677",
    "#556677",
    "#677889",
    "#798394",
    "#642414",
    "#743424",
    "#844434",
    "#945444",
    "#a46454",
    "#b47464",
  ];
  const flat = {
    background: style.background,
    color: style.color,
    fontFamily: "monospace",
    textAlign: "right",
  };
  assert.deepEqual(labelLook(style), flat);
  for (const bad of [
    shades.slice(1),
    [...shades, "#445566"],
    [...shades.slice(1), "red"],
    Array(12).fill(null),
  ]) {
    assert.deepEqual(labelLook({ ...style, shades: bad }), flat);
  }
  const look = labelLook({ ...style, shades });
  const image = look.backgroundImage ?? look.background;
  const match = /url\(["']?data:image\/(bmp|png);base64,([A-Za-z0-9+/=]+)["']?\)/.exec(image);
  assert.ok(match, `missing in-memory picture in ${image}`);
  const data = Buffer.from(match[2], "base64");
  const pixels = match[1] === "bmp" ? bmpPixels(data) : pngPixels(data);
  assert.deepEqual(
    pixels.map((pixel) => `#${pixel}`),
    shades,
  );
  assert.match(look.backgroundColor ?? look.background, /#142536/);
  assert.match(look.backgroundSize ?? look.background, /100%\s+100%/);
  assert.doesNotMatch(look.imageRendering ?? "auto", /pixelated|crisp-edges/);
  assert.match(look.boxShadow, /#142536/);
  assert.match(look.boxShadow, /\b[1-9]\d*(?:\.\d+)?px/);
});

test("a refusal of the service is told in its own words, for a while", async () => {
  const { notice } = await import("../src/display.ts");
  const text = "Google is refusing requests for now. Trying again in 2 min.";
  assert.deepEqual(notice("refused", undefined, {}, text), { text, ms: 8000 });
});

const SCALES = [125, 150, 175, 200];

test("a larger text multiplies the size of each original, so a title stays above its body", () => {
  const size = (line, scale, rows) =>
    fitLabel(label(4), 800, { height: 0.05, line, room: 0.3, rows, scale }, 1280);
  // The smallest and the largest sizes of 100% are in the list too.
  for (const line of [0.01, 0.025, 0.035, 0.2])
    for (const rows of [1, 2])
      for (const scale of SCALES) {
        const [plain, larger] = [size(line, undefined, rows), size(line, scale, rows)];
        assert.ok(
          Math.abs(larger - (plain * scale) / 100) < 0.01,
          `line ${line}, rows ${rows}: ${larger} is not ${scale}% of ${plain}`,
        );
      }
});

test("a larger label uses its free space, then goes back, never below the size at 100%", () => {
  const fit = (characters, place, scale) => {
    const node = label(characters);
    const size = fitLabel(node, 800, { ...place, scale }, 1280);
    return { size, node, height: Number.parseFloat(node.style.height) };
  };
  const seen = { larger: 0, back: 0 };
  for (const characters of [4, 20, 38, 90, 200, 600])
    for (const rows of [1, 2])
      for (const room of [0, 0.03, 0.05, 0.1, 0.2])
        for (const em of [undefined, 0.011])
          for (const scale of SCALES) {
            const place = { height: 0.03, line: 0.025, rows, room, em };
            const [plain, larger] = [fit(characters, place), fit(characters, place, scale)];
            const what = JSON.stringify({ characters, scale, ...place });
            assert.ok(larger.size >= plain.size, `${what}: ${larger.size} < ${plain.size}`);
            assert.ok(larger.height <= Math.max(0.03, room) * 800 + 0.01, `${what}: too tall`);
            const whole = ({ node }) => node.scrollHeight <= node.clientHeight;
            if (whole(plain)) assert.ok(whole(larger), `${what}: some text is hidden`);
            if (larger.size > plain.size) seen.larger++;
            if (larger.size < (plain.size * scale) / 100 - 0.01) seen.back++;
          }
  assert.ok(seen.larger && seen.back, JSON.stringify(seen));
});

test("a larger panel keeps its proportions and never leaves its space", () => {
  const place = (scale, { lines, limit = 0.3, complete = true }) => {
    const style = scale && { scale };
    const blocks = [
      { box: [0, 0, 1, 0.05], line: 0.045, room: 0.1, style },
      { box: [0, 0.1, 1, 0.05], line: 0.025, room: limit - 0.1, style },
    ];
    const panel = { box: [0, 0, 1, 0.15], room: limit, style };
    const measure = (sizes) => sizes.map((size, i) => size * lines[i]);
    return placePanel(panel, blocks, 800, complete, measure, 1280);
  };
  const roomy = place(150, { lines: [1, 2] });
  const wanted = place(undefined, { lines: [1, 2] }).items.map((v) => v.size * 1.5);
  roomy.items.forEach((v, i) => {
    assert.ok(Math.abs(v.size - wanted[i]) < 0.01, `${v.size} is not ${wanted[i]}`);
  });
  for (const lines of [
    [1, 1],
    [1, 4],
    [2, 3],
    [2, 9],
    [3, 30],
  ])
    for (const limit of [0.15, 0.2, 0.3])
      for (const complete of [true, false])
        for (const scale of SCALES) {
          const options = { lines, limit, complete };
          const what = JSON.stringify({ scale, ...options });
          const plain = place(undefined, options);
          const { items, height } = place(scale, options);
          const [title, body] = items;
          items.forEach((v, i) => {
            assert.ok(v.size >= plain.items[i].size - 0.01, `${what}: smaller than at 100%`);
            const whole = (item) => item.height >= item.size * lines[i] - 0.01;
            if (whole(plain.items[i])) assert.ok(whole(v), `${what}: some text is hidden`);
          });
          assert.ok(title.size > body.size, `${what}: the title is not larger`);
          assert.ok(title.top + title.height <= body.top + 0.01, `${what}: one over the other`);
          assert.ok(body.top + body.height <= limit * 800 + 0.01, `${what}: out of the panel`);
          assert.ok(height <= limit * 800 + 0.01, what);
        }
});

test("an enlarged menu entry can wrap into free space below", () => {
  const entry = label(30);
  const size = fitLabel(entry, 800, { height: 0.025, room: 0.08, scale: 125 });
  assert.equal(size, 22.5);
  assert.equal(entry.style.height, "45px");
});
