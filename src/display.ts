import type { CSSProperties } from "react";
import type { Stage } from "./session";
export type Position = "top" | "bottom";
export type Band = Position | "middle" | "whole" | "custom";

export function overlayPosition(band: Band, preferred: Position): Position {
  if (band !== preferred) return preferred;
  return preferred === "top" ? "bottom" : "top";
}

/** Approximate reading time for one visible page, bounded for short and dense text. */
export function readingTime(characters: number) {
  return Math.round(Math.min(18000, Math.max(3500, (characters * 1000) / 17)));
}

export function scrollPage(
  height: number,
  content: number,
  line: number,
  characters: number,
  elapsed: number,
) {
  if (height <= 0 || content <= height || !(line > 0)) return { top: 0, delay: 0 };
  // Move by whole lines. The browser clamps the final step to the bottom.
  const step = Math.max(1, Math.floor((height + 0.5) / line)) * line;
  const pages = 1 + Math.ceil((content - height) / step);
  const duration = readingTime((characters * height) / content);
  const index = Math.floor(elapsed / duration) % pages;
  return { top: Math.min(content - height, index * step), delay: duration - (elapsed % duration) };
}

export function subtitlePages(text: string, limit: number): string[] {
  if (!Number.isSafeInteger(limit) || limit < 1) throw new RangeError("Invalid limit");
  const chars = Array.from(text.trim().replace(/\s+/gu, " "));
  const pages: string[] = [];
  let start = 0;
  while (start < chars.length) {
    let end = start + limit;
    if (end < chars.length && chars[end] !== " ") {
      const space = chars.slice(start, end).lastIndexOf(" ");
      if (space > 0) end = start + space;
    }
    pages.push(chars.slice(start, end).join(""));
    start = end + Number(chars[end] === " ");
  }
  return pages;
}

export function areaFor(x: number, y: number, width: number, height: number) {
  const clamp = (n: number, min: number, max: number) =>
    Math.min(max, Math.max(min, Math.round(n)));
  const left = clamp(x, 0, 95);
  const top = clamp(y, 0, 95);
  return [left, top, clamp(width, 5, 100 - left), clamp(height, 5, 100 - top)].map((n) => n / 100);
}

export function labelBounds([x, y, w, h]: number[]) {
  return {
    left: `${x * 100}%`,
    top: `${y * 100}%`,
    width: `${w * 100}%`,
    height: `${h * 100}%`,
  };
}

const minimumFont = (screen: number) => (11 * screen) / 800;
type Room = {
  height: number;
  line?: number;
  rows?: number;
  room?: number;
  size?: unknown;
  scale?: unknown;
  em?: number;
};
export function magnification({ size, scale }: Pick<Room, "size" | "scale">) {
  return size === undefined &&
    typeof scale === "number" &&
    Number.isInteger(scale) &&
    scale > 100 &&
    scale <= 200
    ? scale / 100
    : 1;
}
function fontSize(screen: number, across: number, label: Room) {
  // A chosen size refers to the 800 pixels of the Deck screen.
  if (typeof label.size === "number") return (label.size * screen) / 800;
  const tall = (label.line ?? label.height) * screen * 0.9;
  // With the width of the original too, a narrow font does not become one more row.
  const natural = label.em ? Math.min(tall, Math.max(label.em * across, tall * 0.7)) : tall;
  return Math.min((36 * screen) / 800, Math.max((12 * screen) / 800, natural));
}
/** The box of a short label is a few pixels taller with a "Q" or a "j" than without. */
const SAME_SIZE = 0.22;
// A repeated edge is evidence of a column only when the opposite edge varies.
export function labelColumns(blocks: (Paragraph & { rows?: number })[]) {
  const edge = (b: Paragraph, fraction: number) => b.box[0] + b.box[2] * fraction;
  return blocks.map((block, index) => {
    const single = (block.rows ?? 1) === 1;
    const matches = (fraction: number) =>
      blocks.flatMap((other, i) =>
        single &&
        (other.rows ?? 1) === 1 &&
        Math.abs(edge(other, fraction) - edge(block, fraction)) <= 0.003
          ? [i]
          : [],
      );
    const left = matches(0);
    const right = matches(1);
    const factor = magnification(block.style ?? {});
    const center = factor > 1 ? matches(0.5) : [];
    const align =
      block.style?.align ??
      (center.length > Math.max(left.length, right.length)
        ? "center"
        : left.length > right.length
          ? "left"
          : right.length > left.length
            ? "right"
            : undefined);
    const peers = align === "right" ? right : align === "left" ? left : center;
    const line = block.line ?? block.box[3];
    const column = peers.find((i) => {
      const other = blocks[i];
      return (
        (!other.style?.align || other.style.align === (align ?? "center")) &&
        factor === magnification(other.style ?? {}) &&
        other.style?.size === block.style?.size &&
        Math.abs((other.line ?? other.box[3]) - line) <=
          SAME_SIZE * Math.max(line, other.line ?? other.box[3])
      );
    });
    return { align, column: column ?? index };
  });
}
/** A longer word takes the free space beside its label before it gets much smaller. In pixels. */
export function widened(
  left: number,
  width: number,
  needed: number,
  [from, until]: number[],
  align: unknown,
) {
  const missing = needed - width;
  if (missing <= 0) return { left, width };
  const before = Math.max(0, left - from);
  const after = align === "right" ? 0 : Math.max(0, until - left - width);
  const centre = align !== "left" && align !== "right";
  let shift = align === "left" ? 0 : Math.min(centre ? missing / 2 : missing, before);
  const extra = Math.min(missing - shift, after);
  if (centre) shift = Math.min(missing - extra, before);
  return { left: left - shift, width: width + shift + extra };
}
export function widenLabel(
  node: HTMLElement,
  view: Pick<Window, "innerWidth" | "innerHeight">,
  label: Room & { box: number[]; sides: number[]; align: unknown },
  size = fontSize(view.innerHeight, view.innerWidth, label) * magnification(label),
) {
  const [x, , w] = label.box;
  const across = view.innerWidth;
  node.style.left = `${x * across}px`;
  node.style.width = "max-content";
  node.style.fontSize = `${size}px`;
  node.style.whiteSpace = "nowrap";
  const needed = Math.ceil(node.getBoundingClientRect().width);
  node.style.whiteSpace = "normal";
  const sides = label.sides.map((side) => side * across);
  const place = widened(x * across, w * across, needed, sides, label.align);
  node.style.left = `${place.left}px`;
  node.style.width = `${place.width}px`;
}
/** Use the size of the original text, then the free space below it, and only then smaller text. */
export function fitLabel(
  node: HTMLElement,
  screen: number,
  label: Room,
  across = 0,
  cap = Infinity,
) {
  const height = label.height * screen;
  const room = Math.max(height, (label.room ?? 0) * screen);
  const original = fontSize(screen, across, label);
  const factor = magnification(label);
  // A crowded neighbour can limit enlargement, but must not shrink a label below 100%.
  const wanted = Math.min(factor > 1 ? Math.max(original, cap) : cap, original * factor);
  const floor = minimumFont(screen);
  // Enlarged entries may wrap into spare height. At the original scale, try smaller text first.
  const growing = factor > 1 || (label.rows ?? 1) > 1 ? wanted : wanted * 0.75;
  // Land exactly on the original size so the remaining steps match the unscaled search.
  let size = wanted;
  for (;;) {
    node.style.fontSize = `${size}px`;
    node.style.height = `${height}px`;
    const wide = node.scrollWidth > node.clientWidth;
    if (!wide && node.scrollHeight <= node.clientHeight) return size;
    if ((!wide && size <= growing && node.scrollHeight <= room) || size <= floor) {
      if (wide) node.style.overflowWrap = "anywhere";
      node.style.height = `${Math.min(room, node.scrollHeight)}px`;
      return size;
    }
    size = Math.max(size > original ? original : floor, size - screen / 800);
  }
}

export function afterClear(
  view: Pick<Window, "requestAnimationFrame" | "cancelAnimationFrame">,
  set: (clear: boolean) => void,
) {
  let id = view.requestAnimationFrame(() => {
    id = view.requestAnimationFrame(() => set(true));
  });
  return () => {
    set(false);
    view.cancelAnimationFrame(id);
  };
}

// The contrast of two colours, from 1 to 21, as in the accessibility rules of the web.
const luminance = (value: string) =>
  [0.2126, 0.7152, 0.0722].reduce((n, c, i) => {
    const v = Number.parseInt(value.slice(1 + i * 2, 3 + i * 2), 16) / 255;
    return n + c * (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  }, 0);
function contrast(a: string, b: string) {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}
const ink = (v: unknown, fallback: string) =>
  typeof v === "string" && /^#[a-f0-9]{6}$/iu.test(v) ? v : fallback;
export const legibleFont = "Atkinson Hyperlegible Next";
const sans = '"Motiva Sans", Arial, Helvetica, sans-serif';
// A picture of 6 x 2 pixels in memory. The browser stretches it into a smooth background.
function shadesImage(value: unknown): string | undefined {
  if (!Array.isArray(value) || value.length !== 12 || value.some((v) => !ink(v, ""))) return;
  const file = new DataView(new ArrayBuffer(94));
  const numbers = [
    [2, 94],
    [10, 54],
    [14, 40],
    [18, 6],
    [22, 2],
    [34, 40],
  ];
  for (const [at, n] of numbers) file.setUint32(at, n, true);
  file.setUint16(0, 0x424d);
  file.setUint16(26, 1, true);
  file.setUint16(28, 24, true);
  value.forEach((shade: string, i) => {
    const rgb = Number.parseInt(shade.slice(1), 16);
    // A BMP starts from the row at the bottom, and each row takes 20 bytes.
    const at = 54 + (i < 6 ? 20 : 0) + (i % 6) * 3;
    file.setUint8(at, rgb & 255);
    file.setUint16(at + 1, rgb >> 8, true);
  });
  const bytes = new Uint8Array(file.buffer);
  return `url("data:image/bmp;base64,${btoa(String.fromCharCode(...bytes))}")`;
}

export function labelLook(style?: Record<string, unknown>, center = true): CSSProperties {
  const bg = ink(style?.background, "#0c111a"),
    fg = ink(style?.color, "#ffffff");
  const opacity = style?.opacity;
  const alpha =
    typeof opacity === "number" && opacity >= 0 && opacity < 100
      ? Math.round((opacity * 255) / 100)
          .toString(16)
          .padStart(2, "0")
      : "";
  const image = alpha ? undefined : shadesImage(style?.shades);
  return {
    background: image ? `${bg} ${image} 0 0 / 100% 100%` : bg + alpha,
    // The first ring hides the outline of the letters. The space between two labels is often only
    // a few pixels.
    ...(image ? { boxShadow: `0 0 0 1px ${bg}, 0 0 3px 1px ${bg}` } : {}),
    color:
      style?.customInk === true || contrast(fg, bg) >= 2.9
        ? fg
        : contrast("#000000", bg) > contrast("#ffffff", bg)
          ? "#000"
          : "#fff",
    fontFamily:
      style?.font === "mono"
        ? "monospace"
        : style?.font === "serif"
          ? "serif"
          : style?.font === "legible"
            ? `"${legibleFont}", ${sans}`
            : sans,
    textAlign:
      style?.align === "right"
        ? "right"
        : style?.align === "center" || (!style?.align && center)
          ? "center"
          : "left",
  };
}

// @decky/ui ControllerInputGamepadButton values (not the raw hardware bit mask).
export type Shortcut = "upper" | "lower" | "panel" | number[] | { device: "evdev"; keys: number[] };
export const buttons: Record<number, string> = {
  0: "A",
  1: "B",
  2: "X",
  3: "Y",
  4: "D-pad up",
  5: "D-pad right",
  6: "D-pad down",
  7: "D-pad left",
  8: "Menu",
  9: "View",
  25: "L3",
  28: "L2",
  29: "R2",
  30: "L1",
  31: "R1",
  32: "L5",
  33: "R5",
  35: "Select",
  36: "Start",
  37: "Left pad click",
  39: "Right pad click",
  41: "R3",
  44: "L4",
  45: "R4",
};
export function steamKeys(value: Shortcut) {
  return Array.isArray(value) ? value : (SHORTCUTS.find((v) => v.data === value)?.buttons ?? []);
}
// A Linux pad and Steam may describe the same physical shortcut with different numbers.
export const padCodes: Record<number, number> = {
  0: 304,
  1: 305,
  2: 307,
  3: 308,
  4: 544,
  5: 547,
  6: 545,
  7: 546,
  8: 315,
  9: 314,
  25: 317,
  28: 312,
  29: 313,
  30: 310,
  31: 311,
  32: 550,
  33: 551,
  35: 314,
  36: 315,
  37: 289,
  39: 290,
  41: 318,
  44: 548,
  45: 549,
};
/** The buttons of a pad from their Linux codes, or nothing for a keyboard or a mouse. */
export function padButtons(codes: number[]) {
  const known = Object.keys(padCodes).map(Number);
  const found = codes.map((code) => known.find((button) => padCodes[button] === code));
  return found.every((button) => button !== undefined) ? found : undefined;
}
function codes(value: Shortcut) {
  return typeof value === "object" && !Array.isArray(value)
    ? value.keys
    : steamKeys(value).map((k) => padCodes[k]);
}
/** Two actions can share a button, not the whole combination: the longer one goes first. */
export function sameButtons(a: Shortcut, b: Shortcut) {
  const [one, two] = [codes(a), codes(b)];
  return one.length > 0 && one.length === two.length && one.every((k) => two.includes(k));
}
export type ShortcutAction = "shortcut" | "pauseShortcut" | "sessionShortcut";
type Bindings = Partial<Record<ShortcutAction, Shortcut>> & {
  deviceKeys?: Partial<Record<ShortcutAction, number[]>>;
};
export function pauseBinding(config: Bindings): Shortcut {
  return (
    config.pauseShortcut ?? (sameButtons(config.shortcut ?? "upper", "lower") ? "upper" : "lower")
  );
}
export function binding(config: Bindings, action: ShortcutAction): Shortcut {
  if (action === "pauseShortcut") return pauseBinding(config);
  return config[action] ?? (action === "shortcut" ? "upper" : "panel");
}
/** The action, maybe the same one, that already uses the buttons of a combination. */
export function conflict(config: Bindings, action: ShortcutAction, device: boolean) {
  const all = (["shortcut", "pauseShortcut", "sessionShortcut"] as const).flatMap((name) => [
    { name, device: false, value: binding(config, name) },
    {
      name,
      device: true,
      value: { device: "evdev", keys: config.deviceKeys?.[name] ?? [] } as const,
    },
  ]);
  const own = all.find((v) => v.name === action && v.device === device);
  const other = (one?: (typeof all)[number]) =>
    one && all.find((v) => v !== one && sameButtons(v.value, one.value));
  // Hide/show leaves its preset to Translate, and the one it moves to can be taken.
  const pause = all.find((v) => v.name === "pauseShortcut" && !v.device);
  return other(own) ?? (other(pause) && pause);
}
export const SHORTCUTS: { data: Shortcut; label: string; buttons: number[] }[] = [
  { data: "upper", label: "L4 + R4", buttons: [44, 45] },
  { data: "lower", label: "L5 + R5", buttons: [32, 33] },
  { data: "panel", label: "Off", buttons: [] },
];
/** What to tell the player over the game, and for how long when it goes away by itself. */
export function notice(
  stage: Stage | undefined,
  last: Stage | undefined,
  config: Bindings,
  refusal = "",
): { text: string; ms?: number } | undefined {
  const label = (action: ShortcutAction) =>
    steamKeys(binding(config, action))
      .map((key) => buttons[key])
      .join(" + ");
  switch (stage) {
    case "loading":
      return { text: "Ludoglot · Loading the model…" };
    case "ready": {
      // Hiding a translation is its own answer. Say it again only after a menu or a pause.
      if (last && last !== "loading" && last !== "off") return;
      const keys = label("shortcut");
      return { text: keys ? `${keys} · Translate` : "Ready to translate", ms: 5000 };
    }
    case "reading":
      return { text: "Reading…" };
    case "translating":
      return { text: "Translating…" };
    case "empty":
      return { text: "No text to translate", ms: 2500 };
    case "failed":
      return { text: "Translation failed. Open the panel for details.", ms: 5000 };
    case "refused":
      return { text: refusal, ms: 8000 };
    case "hidden": {
      const keys = label("pauseShortcut");
      return { text: keys ? `${keys} · Show again` : "Translation hidden", ms: 2500 };
    }
    case "off":
      return { text: "Translation off", ms: 2500 };
    default:
      return;
  }
}

type Column = { box: number[]; room: number; style?: Record<string, unknown> };
type Paragraph = {
  box: number[];
  line?: number;
  room?: number;
  em?: number;
  style?: Record<string, unknown>;
};
/** How much smaller the text can get before a paragraph leaves the place of its original. */
const IN_PLACE = 0.8;

/** Coordinates are pixels relative to the panel. Measure all paragraphs in one browser layout. */
export function placePanel(
  panel: Column,
  blocks: Paragraph[],
  screen: number,
  complete: boolean,
  measure: (sizes: number[], minimum: boolean) => number[],
  across = 0,
) {
  const height = panel.box[3] * screen;
  const limit = Math.max(height, panel.room * screen);
  const tops = blocks.map((b) => Math.round((b.box[1] - panel.box[1]) * screen));
  const rooms = blocks.map((b, i) =>
    Math.min((tops[i + 1] ?? limit) - tops[i], (b.room ?? b.box[3]) * screen),
  );
  const styles = blocks.map((b) => ({
    size: b.style?.size ?? panel.style?.size,
    scale: b.style?.scale ?? panel.style?.scale,
  }));
  const wanted = blocks.map((b, i) =>
    fontSize(screen, across, { height: b.box[3], line: b.line, em: b.em, ...styles[i] }),
  );
  const extra = wanted.map((size, i) => size * (magnification(styles[i]) - 1));
  const steps = screen ? Math.ceil((Math.max(0, ...extra) * 800) / screen) : 0;
  const total = (list: number[]) => list.reduce((sum, n) => sum + n, 0);
  const floor = minimumFont(screen);
  const largest = Math.max(...wanted, floor);
  const minimum = screen ? Math.min(1, floor / Math.min(...wanted)) : 1;
  // Try the spare height of a complete panel first, then resume the usual search at 100%.
  for (let step = -steps; ; step++) {
    const scale = Math.max(minimum, 1 - (Math.max(0, step) * screen) / 800 / largest);
    const sizes = wanted.map((size, i) =>
      step < 0 ? size + extra[i] * (-step / steps) : Math.max(floor, size * scale),
    );
    const measured = measure(sizes, scale <= minimum);
    // Keep each paragraph where its original is, if a little less size is enough.
    const placed = measured.every((h, i) => h <= rooms[i]);
    const fits =
      placed ||
      (complete && (step < 0 || scale <= Math.max(IN_PLACE, minimum)) && total(measured) <= limit);
    if (!fits && (step < 0 || scale > minimum)) continue;
    // At minimum size give short choices their full height before paging longer paragraphs.
    let heights = measured;
    if (!complete) heights = measured.map((h, i) => Math.min(h, Math.max(0, rooms[i])));
    else if (!fits) {
      let left = limit;
      heights = [...measured];
      const order = heights.map((_, i) => i).sort((a, b) => heights[a] - heights[b]);
      order.forEach((i, n) => {
        heights[i] = Math.min(heights[i], left / (order.length - n));
        left -= heights[i];
      });
    }
    let bottom = 0;
    const items = heights.map((h, i) => {
      const top = Math.max(bottom, tops[i]);
      bottom = top + h;
      return { top, height: h, size: sizes[i] };
    });
    let edge = limit;
    for (let i = items.length - 1; i >= 0; i--) {
      const item = items[i];
      edge = item.top = Math.min(item.top, edge - item.height);
    }
    const grown = Math.min(limit, Math.max(height, bottom));
    const background =
      complete && items.length
        ? [[0, grown]]
        : items.map(({ top, height }, i) => [
            top,
            top + Math.max(height, blocks[i].box[3] * screen),
          ]);
    return { items, height: grown, background };
  }
}
