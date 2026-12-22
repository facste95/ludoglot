import type { CSSProperties } from "react";
import { useEffect, useState } from "react";
import type { Position } from "./display";
import { subtitlePages } from "./display";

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
  const color = String(appearance?.color ?? "#ffffff");
  const background = String(appearance?.background ?? "#0a0e14");
  const brightness = (value: string) =>
    [0.299, 0.587, 0.114].reduce(
      (n, c, i) => n + c * Number.parseInt(value.slice(1 + i * 2, 3 + i * 2), 16),
      0,
    );
  const contrast =
    Math.abs(brightness(color) - brightness(background)) > 105
      ? color
      : brightness(background) > 130
        ? "black"
        : "white";
  const look: CSSProperties = appearance
    ? {
        fontFamily:
          appearance.font === "serif"
            ? "serif"
            : appearance.font === "mono"
              ? "monospace"
              : "sans-serif",
        fontSize: appearance.replace
          ? "2.7vh"
          : Math.min(3.5, Math.max(2.4, Number(appearance.size) / 8)) + "vh",
        color: contrast,
        background,
        textAlign:
          appearance.align === "left" ? "left" : appearance.align === "right" ? "right" : "center",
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
