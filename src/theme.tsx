import type { ReactNode } from "react";

export const accents = {
  Model: "#3ea6ff",
  Reading: "#35c4a5",
  Look: "#f0b35a",
  Keys: "#b69bff",
  Words: "#7fd37a",
};
export const muted = "#c4cbd5";
export const singleLine = {
  display: "block",
  overflow: "hidden",
  whiteSpace: "nowrap",
  textOverflow: "ellipsis",
} as const;
export function Icon({
  path = "M3 3h18v14H10l-6 4v-4H3z M7 8h10l-3-3 M17 12H7l3 3",
}: {
  path?: string;
}) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      width="1.2em"
      height="1.2em"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={path} />
    </svg>
  );
}

export function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section
      style={{
        background: "#23262e",
        borderLeft: "3px solid var(--ludo-accent)",
        borderRadius: 8,
        marginBottom: 12,
        padding: "10px 12px",
      }}
    >
      <strong
        style={{
          display: "block",
          marginBottom: 6,
          color: "var(--ludo-accent)",
          fontSize: "0.92em",
        }}
      >
        {title}
      </strong>
      <div style={{ color: "#eef2f6" }}>{children}</div>
    </section>
  );
}

const chips: Record<string, string> = {
  Offline: accents.Words,
  Online: accents.Model,
  Free: accents.Reading,
  "Your key": accents.Look,
  "Your account": accents.Look,
  Recommended: "#ffcf64",
  Translates: accents.Model,
  "Follows the story": accents.Keys,
};
export function Chip({ label }: { label: string }) {
  const missing = label.endsWith(" missing");
  const color = missing ? "#ff947b" : (chips[label] ?? muted);
  return (
    <span
      style={{
        fontSize: 13,
        fontWeight: 600,
        padding: "1px 5px",
        borderRadius: 5,
        color: missing ? color : "#111720",
        background: missing ? "#291c20" : color,
        border: `1px solid ${color}`,
      }}
    >
      {/^\d.*[MG]B$/.test(label) && "↓ "}
      {label}
    </span>
  );
}

export const choiceStyle = {
  display: "flex",
  alignItems: "center",
  gap: 10,
  width: "100%",
  minWidth: 0,
  height: "auto",
  textAlign: "left",
  whiteSpace: "normal",
  lineHeight: 1.3,
  padding: "9px 12px",
  borderRadius: 8,
} as const;
