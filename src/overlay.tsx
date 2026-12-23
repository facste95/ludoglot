import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Block } from "./session";
import type { Position } from "./display";
import { fitLabel, labelLook, labelBounds, subtitlePages } from "./display";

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
const LINE_HEIGHT = 1.12;

export function Subtitle({ text, position }: { text: string; position: Position }) {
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

function Label({ block }: { block: Block }) {
  const ref = useRef<HTMLDivElement>(null);
  const { text, style, line, rows = 1, room } = block;
  const height = block.box[3];
  useLayoutEffect(() => {
    const node = ref.current;
    const view = node?.ownerDocument.defaultView;
    if (!node || !view) return;
    const fit = () => fitLabel(node, view.innerHeight, { height, line, rows, room, size: style?.size });
    fit();
    view.addEventListener("resize", fit);
    return () => view.removeEventListener("resize", fit);
  }, [text, height, line, rows, room, style?.size, style?.font]);
  useEffect(() => {
    // A Deck refresh unmounts every label. Use the same clock across refreshes
    // so text longer than two pages can still be read in full.
    const advance = () => {
      const node = ref.current;
      if (!node || node.scrollHeight <= node.clientHeight) return;
      const line = Number.parseFloat(node.style.fontSize) * LINE_HEIGHT;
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
        ...labelBounds(block.box),
        ...labelLook(style, rows < 2),
        boxSizing: "border-box",
        padding: "0 2px",
        overflow: "hidden",
        overflowWrap: "anywhere",
        fontWeight: 500,
        lineHeight: LINE_HEIGHT,
        whiteSpace: "normal",
      }}
    >
      {text}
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
        <Label key={i} block={block} />
      ))}
    </div>
  );
}
