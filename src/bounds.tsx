import { PanelSectionRow, SliderField } from "@decky/ui";

// Both editors show percentages. Keep the original fractional positions until the user moves one.
export function BoundsFields({
  values,
  minSize,
  disabled = false,
  change,
}: {
  values: number[];
  minSize: number;
  disabled?: boolean;
  change: (index: number, percent: number) => void;
}) {
  return (
    <>
      {["Left", "Top", "Width", "Height"].map((label, i) => {
        const min = i < 2 ? 0 : minSize;
        // A decimal such as 0.8 must leave the entire remaining 20% available.
        const max = Math.floor(100 - values[(i + 2) % 4] + 1e-8);
        const value = Math.round(values[i]);
        return (
          <PanelSectionRow key={label}>
            {max > min ? (
              <SliderField
                label={label}
                disabled={disabled}
                min={min}
                max={max}
                step={1}
                valueSuffix="%"
                showValue
                value={Math.min(max, Math.max(min, value))}
                onChange={(v) => change(i, v)}
              />
            ) : (
              <div>{`${label} · ${value}%`}</div>
            )}
          </PanelSectionRow>
        );
      })}
    </>
  );
}
