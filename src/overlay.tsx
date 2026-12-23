import type { CSSProperties } from "react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Block } from "./session";
import type { Position } from "./display";
import { labelLook, labelWidths, subtitlePages } from "./display";

export function Outline({ box }: { box: number[] }) {
  return (
    <div
      aria-hidden="true"
      style={{
        position: "fixed",
        zIndex: 9000,
        pointerEvents: "none",
        boxSizing: "border-box",
        left: box[0] + "vw",
        top: box[1] + "vh",
        width: box[2] + "vw",
        height: box[3] + "vh",
        border: "3px solid #73d5ff",
        boxShadow: "0 0 0 1px #071522, inset 0 0 0 1px #071522",
      }}
    />
  );
}

const CJK_LIMIT = 54;
const DEFAULT_LIMIT = 86;
const PAGE_MS = 3600;

export function Subtitle({
  text,
  position,
  appearance,
}: {
  text: string;
  position: Position;
  appearance?: Record<string, unknown>;
}) {
  const pages = subtitlePages(
    text,
    /[\u3000-\u9fff\uac00-\ud7af]/u.test(text) ? CJK_LIMIT : DEFAULT_LIMIT,
  );
  const [page, setPage] = useState(0);
  useEffect(() => {
    if (pages.length < 2) return;
    const timer = setInterval(() => setPage((n) => (n + 1) % pages.length), PAGE_MS);
    return () => clearInterval(timer);
  }, [pages.length]);
  const box = appearance?.box as number[] | undefined;
  const look: CSSProperties = appearance
    ? {
        ...labelLook(appearance),
        fontSize: appearance.replace
          ? "2.7vh"
          : Math.min(3.5, Math.max(2.4, Number(appearance.size) / 8)) + "vh",
        ...(box && appearance.replace
          ? {
              left: box[0] * 100 + "vw",
              top:
                (appearance.replace === "top" ? 0 : appearance.replace === "middle" ? 35 : 70) +
                box[1] * 30 +
                "vh",
              bottom: "auto",
              transform: "none",
              width: box[2] * 100 + "vw",
              maxWidth: "100vw",
              height: box[3] * 30 + "vh",

              padding: ".1em",
              display: "grid",
              alignItems: "center",
            }
          : box && appearance.confidence
            ? {
                left: Math.max(42, Math.min(58, 100 * (box[0] + box[2] / 2))) + "%",
              }
            : {}),
      }
    : {};
  return (
    <div
      role="status"
      style={{
        position: "fixed",
        zIndex: 9000,
        left: "50%",
        transform: "translateX(-50%)",
        [position]: "7.5vh",
        pointerEvents: "none",
        width: "max-content",
        maxWidth: "82vw",
        boxSizing: "border-box",
        padding: "0.55em 1em",
        fontSize: "min(2.1vw, 3.5vh)",
        fontWeight: 600,
        lineHeight: 1.28,
        color: "white",
        background: "rgba(10,14,20,.91)",
        borderRadius: ".42em",
        textAlign: "center",
        overflowWrap: "anywhere",
        whiteSpace: "normal",
        ...look,
      }}
    >
      {pages[page]}
      {pages.length > 1 && (
        <small style={{ marginLeft: ".65em", color: "inherit" }}>
          {page + 1}/{pages.length}
        </small>
      )}
    </div>
  );
}

function Label({ block, neighbours }: { block: Block; neighbours: Block[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [, y, , h] = block.box;
  const style = block.style;
  useLayoutEffect(() => {
    const node = ref.current;
    const view = node?.ownerDocument.defaultView;
    if (!node || !view) return;
    const fit = () => {
      let size = Math.max(
        12,
        Math.min(36, (Number(style?.size ?? h * 720) * view.innerHeight) / 800),
      );
      node.style.fontSize = size + "px";
      const overflow = () =>
        node.scrollHeight > node.clientHeight || node.scrollWidth > node.clientWidth;
      for (const { left, right } of labelWidths(block, neighbours)) {
        node.style.left = left * 100 + "%";
        node.style.width = (right - left) * 100 + "%";
        if (!overflow()) break;
      }
      while (size > 11 && overflow()) node.style.fontSize = --size + "px";
    };
    fit();
    view.addEventListener("resize", fit);
    return () => view.removeEventListener("resize", fit);
  }, [block, neighbours, h, style]);
  useEffect(() => {
    // A Deck refresh unmounts every label. Use the same clock across refreshes
    // so text longer than two pages can still be read in full.
    const advance = () => {
      const node = ref.current;
      if (!node || node.scrollHeight <= node.clientHeight) return;
      const line = Number.parseFloat(node.style.fontSize) * 1.04;
      const step = Math.max(line, node.clientHeight - line);
      const pages = 1 + Math.ceil((node.scrollHeight - node.clientHeight) / step);
      node.scrollTop = (Math.floor(performance.now() / 3000) % pages) * step;
    };
    advance();
    const timer = setInterval(advance, 300);
    return () => clearInterval(timer);
  }, []);
  return (
    <div
      ref={ref}
      style={{
        position: "absolute",
        top: y * 100 + "%",
        height: h * 100 + "%",
        ...labelLook(style, h < 0.065),
        boxSizing: "border-box",
        padding: "0 2px",
        overflow: "hidden",
        overflowWrap: "anywhere",
        fontWeight: 500,
        lineHeight: 1.04,
        whiteSpace: "normal",
      }}
    >
      {block.text}
    </div>
  );
}

export function Page({ blocks }: { blocks: Block[] }) {
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9000,
        pointerEvents: "none",
        overflow: "hidden",
      }}
    >
      {blocks.map((block, i) => (
        <Label key={i + "-" + block.text} block={block} neighbours={blocks} />
      ))}
    </div>
  );
}
