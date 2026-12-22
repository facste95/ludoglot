import { useEffect, useState } from "react";
import type { Position } from "./display";
import { subtitlePages } from "./display";

export function Subtitle({ text, position }: { text: string; position: Position }) {
  const pages = subtitlePages(text, /[\u3000-\u9fff\uac00-\ud7af]/u.test(text) ? 54 : 86);
  const [page, setPage] = useState(0);
  useEffect(() => {
    if (pages.length < 2) return;
    const timer = setInterval(() => setPage((n) => (n + 1) % pages.length), 3600);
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
        <small style={{ marginLeft: ".65em", color: "#b1dfff" }}>
          {page + 1}/{pages.length}
        </small>
      )}
    </div>
  );
}
