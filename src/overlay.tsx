import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Position } from "./display";
import {
  fitLabel,
  labelBounds,
  labelLook,
  placePanel,
  readingTime,
  scrollPage,
  subtitlePages,
  widenLabel,
} from "./display";
import type { Block, PanelBox } from "./session";

export function Outline({ box }: { box: number[] }) {
  return (
    <div
      aria-hidden="true"
      style={{
        position: "fixed",
        zIndex: 9000,
        pointerEvents: "none",
        boxSizing: "border-box",
        left: `${box[0]}vw`,
        top: `${box[1]}vh`,
        width: `${box[2]}vw`,
        height: `${box[3]}vh`,
        border: "3px solid #73d5ff",
        boxShadow: "0 0 0 1px #071522, inset 0 0 0 1px #071522",
      }}
    />
  );
}

const CJK_LIMIT = 54;
const DEFAULT_LIMIT = 86;

const LINE_HEIGHT = 1.12;

export function Subtitle({ text, position }: { text: string; position: Position }) {
  const pages = subtitlePages(
    text,
    /[\u3000-\u9fff\uac00-\ud7af]/u.test(text) ? CJK_LIMIT : DEFAULT_LIMIT,
  );
  const [page, setPage] = useState(0);
  useEffect(() => {
    if (pages.length < 2) return;
    const timer = setTimeout(
      () => setPage((n) => (n + 1) % pages.length),
      readingTime(Array.from(pages[page]).length),
    );
    return () => clearTimeout(timer);
  }, [page, text]);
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

// A Deck refresh can remount a scrolling label. Keep its clock only across
// that short gap, so a new reading starts on the first page.
const recentlyHidden = new Map<string, { started: number; timer: ReturnType<typeof setTimeout> }>();

function Label({ block, panel }: { block: Block; panel?: PanelBox }) {
  const ref = useRef<HTMLDivElement>(null);
  const { text, style, line, rows = 1, room, em, indent = 0 } = block;
  const height = block.box[3];
  const place = JSON.stringify([block.box, block.sides]);
  useLayoutEffect(() => {
    const node = ref.current;
    const view = node?.ownerDocument.defaultView;
    if (!node || !view || panel) return;
    const label = { height, line, rows, room, em, size: style?.size };
    const { box, sides } = block;
    const fit = () => {
      if (rows < 2 && sides) widenLabel(node, view, { ...label, box, sides, align: style?.align });
      fitLabel(node, view.innerHeight, label, view.innerWidth);
    };
    fit();
    view.addEventListener("resize", fit);
    return () => view.removeEventListener("resize", fit);
  }, [panel, text, place, height, line, rows, room, em, style?.size, style?.font]);
  useEffect(() => {
    const node = ref.current;
    const view = node?.ownerDocument.defaultView;
    if (!node || !view) return;
    const key = JSON.stringify([place, text]);
    const previous = recentlyHidden.get(key);
    if (previous) {
      clearTimeout(previous.timer);
      recentlyHidden.delete(key);
    }
    const started = previous?.started ?? performance.now();
    const length = Array.from(text).length;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const advance = () => {
      clearTimeout(timer);
      const { top, delay } = scrollPage(
        node.clientHeight,
        node.scrollHeight,
        Number.parseFloat(node.style.fontSize) * LINE_HEIGHT,
        length,
        performance.now() - started,
      );
      node.scrollTop = top;
      timer = delay ? setTimeout(advance, Math.ceil(delay)) : undefined;
    };
    advance();
    view.addEventListener("resize", advance);
    return () => {
      view.removeEventListener("resize", advance);
      clearTimeout(timer);
      if (timer !== undefined) {
        clearTimeout(recentlyHidden.get(key)?.timer);
        recentlyHidden.set(key, {
          started,
          timer: setTimeout(() => recentlyHidden.delete(key), 800),
        });
      }
    };
  }, [place, text, panel, line, rows, room, style?.size, style?.font]);
  const align = style?.align;
  const share = (x: number) => (panel ? ((x - panel.box[0]) / panel.box[2]) * 100 : 0);
  const left = align === "center" || align === "right" ? 0 : share(block.box[0]);
  const right = align === "right" ? share(block.box[0] + block.box[2]) : 100;
  return (
    <div
      ref={ref}
      style={{
        position: "absolute",
        ...labelBounds(block.box),
        ...labelLook(style, !panel && rows < 2),
        ...(panel
          ? {
              // Translations are often longer, so they can use the whole width of the column.
              left: `${left}%`,
              width: `${right - left}%`,
              background: "transparent",
              color: typeof style?.color === "string" ? style.color : labelLook(panel.style).color,
            }
          : {}),
        boxSizing: "border-box",
        padding: "0 2px",
        // The rows after the first one hang below the speaker, as in the game.
        ...(panel && indent && align !== "right" && align !== "center"
          ? { paddingLeft: `calc(2px + ${indent * 100}vw)`, textIndent: `${-indent * 100}vw` }
          : {}),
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

function Column({
  panel,
  blocks,
  complete,
}: {
  panel: PanelBox;
  blocks: Block[];
  complete: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const content = JSON.stringify([panel, blocks, complete]);
  useLayoutEffect(() => {
    const node = ref.current;
    const view = node?.ownerDocument.defaultView;
    if (!node || !view) return;
    const labels = Array.from(node.children) as HTMLElement[];
    const fit = () => {
      const plan = placePanel(
        panel,
        blocks,
        view.innerHeight,
        complete,
        (sizes) => {
          labels.forEach((label, i) => {
            label.style.height = "auto";
            label.style.fontSize = `${sizes[i]}px`;
          });
          return labels.map((label) => label.scrollHeight);
        },
        view.innerWidth,
      );
      const color = labelLook(panel.style).background;
      const strips = plan.background.map(
        ([top, bottom]) =>
          `transparent ${top}px, ${color} ${top}px ${bottom}px, transparent ${bottom}px`,
      );
      node.style.background = complete ? String(color) : `linear-gradient(${strips.join(",")})`;
      node.style.height = `${plan.height}px`;
      plan.items.forEach(({ top, height }, i) => {
        labels[i].style.top = `${top}px`;
        labels[i].style.height = `${height}px`;
      });
    };
    fit();
    view.addEventListener("resize", fit);
    return () => view.removeEventListener("resize", fit);
  }, [content]);
  return (
    <div ref={ref} style={{ position: "absolute", ...labelBounds(panel.box) }}>
      {blocks.map((block, i) => (
        <Label key={i} panel={panel} block={block} />
      ))}
    </div>
  );
}

export function Page({ blocks, panels = [] }: { blocks: Block[]; panels?: PanelBox[] }) {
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
      {panels.map((panel, i) => {
        const members = blocks.filter((b) => b.panel === i).sort((a, b) => a.box[1] - b.box[1]);
        const complete = panel.count === members.length;
        return (
          members.length > 0 && (
            <Column key={i} panel={panel} blocks={members} complete={complete} />
          )
        );
      })}
      {blocks
        .filter((b) => b.panel === undefined || !panels[b.panel])
        .map((block, i) => (
          <Label key={i} block={block} />
        ))}
    </div>
  );
}
