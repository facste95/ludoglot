export type Position = "top" | "bottom";
export type Band = Position | "middle";

export function overlayPosition(band: Band, preferred: Position): Position {
  if (band !== preferred) return preferred;
  return preferred === "top" ? "bottom" : "top";
}

export function subtitlePages(text: string, limit: number): string[] {
  if (!Number.isSafeInteger(limit) || limit < 1) throw new RangeError("Limite non valido");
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
