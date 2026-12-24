export type Box = [number, number, number, number];
export type Point = [number, number];

const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, Math.round(n)));

export function fit(width: number, height: number): Point {
  const w = Math.min(width, height * 1.6);
  return [w, w / 1.6];
}

export function move([x, y, w, h]: Box, dx: number, dy: number): Box {
  return [clamp(x + dx, 0, 100 - w), clamp(y + dy, 0, 100 - h), w, h];
}

export function resize([x, y, w, h]: Box, dx: number, dy: number, corner = "se"): Box {
  const left = corner.includes("w") ? clamp(x + dx, 0, x + w - 5) : x;
  const top = corner.includes("n") ? clamp(y + dy, 0, y + h - 5) : y;
  const right = corner.includes("e") ? clamp(x + w + dx, x + 5, 100) : x + w;
  const bottom = corner.includes("s") ? clamp(y + h + dy, y + 5, 100) : y + h;
  return [left, top, right - left, bottom - top];
}

export function draw([x, y]: Point, [a, b]: Point): Box {
  const left = clamp(Math.min(x, a), 0, 95);
  const top = clamp(Math.min(y, b), 0, 95);
  return [
    left,
    top,
    clamp(Math.max(x, a) - left, 5, 100 - left),
    clamp(Math.max(y, b) - top, 5, 100 - top),
  ];
}
