import type { CSSProperties } from "react";
export type Position = "top" | "bottom";
export type Band = Position | "middle" | "whole" | "custom";

export function overlayPosition(band: Band, preferred: Position): Position {
  if (band !== preferred) return preferred;
  return preferred === "top" ? "bottom" : "top";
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
    left: x * 100 + "%",
    top: y * 100 + "%",
    width: w * 100 + "%",
    height: h * 100 + "%",
  };
}

const MIN_FONT = 11;
type Room = { height: number; line?: number; rows?: number; room?: number; size?: unknown };
/** Use the size of the original text, then the free space below it, and only then smaller text. */
export function fitLabel(node: HTMLElement, screen: number, label: Room) {
  const height = label.height * screen;
  const room = Math.max(height, (label.room ?? 0) * screen);
  // A chosen size refers to the 800 pixels of the Deck screen.
  const wanted =
    typeof label.size === "number"
      ? (label.size * screen) / 800
      : Math.min(36, Math.max(12, (label.line ?? label.height) * screen * 0.9));
  // A menu entry looks better slightly smaller than on two lines.
  const growing = (label.rows ?? 1) > 1 ? wanted : wanted * 0.75;
  for (let size = wanted; ; size = Math.max(MIN_FONT, size - 1)) {
    node.style.fontSize = size + "px";
    node.style.height = height + "px";
    const wide = node.scrollWidth > node.clientWidth;
    if (!wide && node.scrollHeight <= node.clientHeight) return;
    if ((!wide && size <= growing && node.scrollHeight <= room) || size <= MIN_FONT) {
      node.style.height = Math.min(room, node.scrollHeight) + "px";
      return;
    }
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

const brightness = (value: string) =>
  [0.299, 0.587, 0.114].reduce(
    (n, c, i) => n + c * Number.parseInt(value.slice(1 + i * 2, 3 + i * 2), 16),
    0,
  );
const ink = (v: unknown, fallback: string) =>
  typeof v === "string" && /^#[a-f0-9]{6}$/iu.test(v) ? v : fallback;
export function labelLook(style?: Record<string, unknown>, center = true): CSSProperties {
  const bg = ink(style?.background, "#0c111a"),
    fg = ink(style?.color, "#ffffff");
  const opacity = style?.opacity;
  const alpha =
    typeof opacity === "number" && opacity >= 0 && opacity < 100
      ? Math.round((opacity * 255) / 100).toString(16).padStart(2, "0")
      : "";
  return {
    background: bg + alpha,
    color:
      style?.customInk === true || Math.abs(brightness(fg) - brightness(bg)) > 105
        ? fg
        : brightness(bg) > 130 ? "#000" : "#fff",
    fontFamily:
      style?.font === "mono" ? "monospace" : style?.font === "serif" ? "serif" : "sans-serif",
    textAlign:
      style?.align === "right"
        ? "right"
        : style?.align === "center" || (!style?.align && center)
          ? "center"
          : "left",
  };
}

// @decky/ui ControllerInputGamepadButton values (not the raw hardware bit mask).
const GUIDE = 34;
export type Shortcut = "upper" | "lower" | "panel";
export const SHORTCUTS: { data: Shortcut; label: string; buttons: number[] }[] = [
  { data: "upper", label: "L4 + R4", buttons: [44, 45] },
  { data: "lower", label: "L5 + R5", buttons: [32, 33] },
  { data: "panel", label: "Panel only", buttons: [] },
];
export function chord(name: Shortcut) {
  const keys = SHORTCUTS.find((v) => v.data === name)?.buttons ?? [];
  const held = new Map<number, Set<number>>();
  return (index: number, button: number, down: boolean) => {
    if (!keys.length || (!keys.includes(button) && button !== GUIDE)) return false;
    const buttons = held.get(index) ?? new Set<number>();
    if (!down) {
      buttons.delete(button);
      return false;
    }
    if (buttons.has(button)) return false;
    buttons.add(button);
    held.set(index, buttons);
    return !buttons.has(GUIDE) && keys.every((k) => buttons.has(k));
  };
}
