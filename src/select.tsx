import { DialogButton, Field, Focusable } from "@decky/ui";
import { useEffect, useRef, useState } from "react";

type Option<T> = { data: T; label: string };
type Props<T> = {
  label: string;
  description?: string;
  disabled?: boolean;
  selectedOption: T;
  rgOptions: Option<T>[];
  onChange: (option: Option<T>) => void;
};
/** Beside its label there is room for a short value only. In characters. */
const SHORT = 11;
const same = (a: unknown, b: unknown) => a === b || JSON.stringify(a) === JSON.stringify(b);

/**
 * A menu that opens inside the panel. Steam draws its own in the main window, and over a game that
 * closes Quick Access: the panel comes back with the focus elsewhere and what it was doing lost.
 */
export function Select<T>(props: Props<T>) {
  const { label, description, disabled, selectedOption, rgOptions, onChange } = props;
  const [opened, setOpened] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const open = opened && !disabled;
  const find = (selector: string) => root.current?.querySelector<HTMLElement>(selector);
  useEffect(() => {
    if (!open) return;
    (find("[aria-selected=true]") ?? find("[role=option]"))?.focus();
    // Moving on to another setting closes the list, like B.
    const node = root.current;
    const leave = ({ relatedTarget }: FocusEvent) => {
      if (relatedTarget && !node?.contains(relatedTarget as Node)) setOpened(false);
    };
    node?.addEventListener("focusout", leave);
    return () => node?.removeEventListener("focusout", leave);
  }, [open]);
  function close() {
    // Before the list goes away, or Steam moves the focus to the top of the panel.
    find("[aria-haspopup]")?.focus();
    setOpened(false);
  }
  const current = rgOptions.find((option) => same(option.data, selectedOption));
  const value = current?.label ?? "Choose…";
  const below = value.length > SHORT;
  return (
    <div ref={root}>
      <Field
        label={label}
        description={description}
        disabled={disabled}
        childrenLayout={below ? "below" : "inline"}
        childrenContainerWidth={below ? "max" : "min"}
        bottomSeparator={open ? "none" : "standard"}
      >
        <DialogButton
          {...{ "aria-haspopup": "listbox", "aria-expanded": open }}
          disabled={disabled}
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
            width: below ? "100%" : "auto",
            minWidth: 0,
            padding: "10px 14px",
          }}
          onClick={() => (open ? close() : setOpened(true))}
        >
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {value}
          </span>
          <span
            style={{
              flex: "none",
              borderLeft: "6px solid transparent",
              borderRight: "6px solid transparent",
              borderTop: "7px solid currentColor",
              transform: open ? "rotate(180deg)" : undefined,
            }}
          />
        </DialogButton>
      </Field>
      {open && (
        <Focusable
          role="listbox"
          onCancelButton={(e) => {
            e.stopPropagation();
            close();
          }}
          onCancelActionDescription="Close"
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 2,
            maxHeight: 250,
            overflowY: "auto",
            padding: "4px 2px 12px",
          }}
        >
          {rgOptions.map((option) => (
            <DialogButton
              key={JSON.stringify(option.data)}
              {...{ role: "option", "aria-selected": option === current }}
              style={{
                flex: "none",
                width: "100%",
                minWidth: 0,
                padding: "9px 12px",
                fontSize: 15,
                textAlign: "left",
                boxShadow: option === current ? "inset 3px 0 currentColor" : undefined,
              }}
              onClick={() => {
                close();
                if (option !== current) onChange(option);
              }}
            >
              {option.label}
            </DialogButton>
          ))}
        </Focusable>
      )}
    </div>
  );
}
