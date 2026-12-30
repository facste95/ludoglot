import { useLayoutEffect, useRef } from "react";
import type { AI } from "./ai";
import { Page } from "./overlay";

const viewport = { innerWidth: 800, innerHeight: 600 };
// The boxes of the invented game: labels take their colors, as they do over a real one.
const BUTTON = "#22384f";
const DIALOGUE = "#10192b";

export function Preview({ style }: { style: NonNullable<AI["baseStyle"]> }) {
  const stage = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const node = stage.current;
    const parent = node?.parentElement;
    const view = node?.ownerDocument.defaultView;
    if (!node || !parent || !view) return;
    const resize = () => {
      node.style.transform = `scale(${parent.clientWidth / viewport.innerWidth})`;
    };
    resize();
    if (!view.ResizeObserver) return;
    const observer = new view.ResizeObserver(resize);
    observer.observe(parent);
    return () => observer.disconnect();
  }, []);
  const look = { ...style, customInk: !!style.color };
  const choices = ["Set sail", "Map", "Rest"].map((text, i) => ({
    text,
    box: [0.075, 0.1 + i * 0.135, 0.28, 0.045],
    room: 0.075,
    line: 0.045,
    style: { ...look, background: look.background ?? BUTTON, align: "center" },
  }));
  const dialogue = { ...look, background: look.background ?? DIALOGUE, align: "left" as const };
  return (
    <section
      aria-label="Preview"
      style={{
        width: "100%",
        aspectRatio: "4 / 3",
        position: "relative",
        overflow: "hidden",
        borderRadius: 6,
        pointerEvents: "none",
      }}
    >
      <div
        ref={stage}
        style={{
          position: "absolute",
          width: viewport.innerWidth,
          height: viewport.innerHeight,
          transformOrigin: "top left",
          background:
            "radial-gradient(circle at 72% 25%, #fff3be 0 7%, transparent 7.2%), linear-gradient(#485689, #efa587 46%, #ffe1a6 52%, #608ca1 52%, #183358)",
        }}
      >
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "#48476a",
            clipPath:
              "polygon(0 29%, 14% 21%, 32% 26%, 42% 23%, 65% 52%, 79% 52%, 100% 28%, 100% 52%, 0 52%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "#172e42",
            clipPath: "polygon(0 38%, 31% 55%, 56% 61%, 30% 67%, 0 75%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: "67%",
            top: "40%",
            width: "12%",
            height: "18%",
            background: "#ffe6bd",
            clipPath:
              "polygon(53% 0, 53% 83%, 58% 83%, 58% 10%, 95% 77%, 58% 77%, 58% 83%, 100% 83%, 82% 100%, 18% 100%, 0 83%, 53% 83%, 53% 77%, 0 77%)",
          }}
        />
        {choices.map(({ text, box: [, top] }) => (
          <div
            key={text}
            style={{
              position: "absolute",
              left: "5.5%",
              top: `${100 * top - 3}%`,
              width: "32%",
              height: "10.5%",
              boxSizing: "border-box",
              background: BUTTON,
              border: "2px solid #7f9bb3",
              borderRadius: 8,
            }}
          />
        ))}
        <div
          style={{
            position: "absolute",
            inset: "62% 4% 5%",
            background: DIALOGUE,
            border: "2px solid #c9a867",
            borderRadius: 12,
          }}
        />
        <Page
          viewport={viewport}
          blocks={[
            ...choices,
            {
              text: "Mira",
              box: [0.075, 0.665, 0.29, 0.05],
              room: 0.09,
              line: 0.05,
              style: { ...dialogue, color: look.color ?? "#ffe8ac" },
            },
            {
              text: "We can reach the island by dawn.",
              box: [0.075, 0.765, 0.85, 0.05],
              room: 0.16,
              rows: 2,
              line: 0.05,
              style: dialogue,
            },
          ]}
        />
      </div>
    </section>
  );
}
