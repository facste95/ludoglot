import { Focusable, GamepadButton, Navigation, QuickAccessTab, Router } from "@decky/ui";
import { type PointerEvent, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { areaFor, overlayPosition } from "./display";
import { type Box, draw, fit, move, type Point, resize } from "./geometry";
import { keep } from "./profile";
import { rpc } from "./rpc";
import { type Controller, report, type Settings } from "./session";
import { currentGame, menuVisible } from "./steam";

export const areaRoute = "/ludoglot-area";
type Edit = { controller: Controller; game: number; config: Settings; picture?: string };
let edit: Edit | undefined;
const listeners = new Set<() => void>();
function publish(next?: Edit) {
  edit = next;
  for (const notify of listeners) notify();
}
function subscribe(fn: () => void) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
export function useEdit() {
  return useSyncExternalStore(subscribe, () => edit);
}
function valid(value: Edit) {
  return value === edit && currentGame().id === value.game && !value.controller.snapshot().active;
}
export function cancelArea(back = true) {
  if (!edit) return;
  const routed = edit.picture !== undefined;
  edit.picture = undefined;
  publish();
  if (back && routed) Navigation.NavigateBack();
}
export function checkArea() {
  if (edit && !valid(edit)) cancelArea();
}
const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
export async function chooseArea(controller: Controller, game: number, config: Settings) {
  if (edit || controller.snapshot().active || currentGame().id !== game) return;
  const value: Edit = { controller, game, config };
  publish(value);
  try {
    Navigation.CloseSideMenus();
    for (let i = 0; i < 30 && edit === value && menuVisible(); i++) await wait(100);
    await wait(250);
    if (!valid(value)) return;
    const picture = menuVisible() ? "" : await rpc("picture", game).catch(() => "");
    if (!valid(value)) return;
    value.picture = picture || "";
    Navigation.Navigate(areaRoute);
  } catch (error) {
    report("area", error);
    if (edit === value) cancelArea(false);
  } finally {
    if (value.picture === undefined && edit === value) cancelArea(false);
  }
}

const whole: Box = [0, 0, 100, 100];
const shapes: Record<string, Box> = {
  "Bottom third": [0, 67, 100, 33],
  Centre: [10, 20, 80, 60],
  Whole: whole,
};
const dimensions = (view: Window) => fit(view.innerWidth - 116, view.innerHeight - 82);
type Drag = { id: number; start: Point; box: Box; kind: string };
function point(e: PointerEvent<HTMLDivElement>): Point {
  const rect = e.currentTarget.getBoundingClientRect();
  return [
    ((e.clientX - rect.left) * 100) / rect.width,
    ((e.clientY - rect.top) * 100) / rect.height,
  ];
}
export function Picker() {
  const value = useEdit();
  const [[width, height], size] = useState<Point>([738, 461]);
  const frame = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<Box>(() => {
    const area = value?.config.area;
    if (!area) return shapes.Centre;
    const [x, y, w, h] = area.map((n) => n * 100);
    return draw([x, y], [x + w, y + h]);
  });
  const drag = useRef<Drag | undefined>(undefined);
  const [resizing, setResizing] = useState(false);
  useEffect(() => {
    // The plugin runs in another page of Steam, with a size of its own.
    const view = frame.current?.ownerDocument.defaultView;
    const update = () => view && size(dimensions(view));
    update();
    view?.addEventListener("resize", update);
    return () => {
      view?.removeEventListener("resize", update);
      if (value === edit) cancelArea(false);
    };
  }, [value]);
  if (!value) return null;
  function finish(save: boolean) {
    if (!value || edit !== value) return;
    const same = valid(value);
    if (save && same) {
      const { controller, game, config } = value;
      const band = box.join() === whole.join() ? "whole" : "custom";
      const current = controller.drafts.get(game) ?? config;
      void keep(controller, game, {
        ...current,
        band,
        position: overlayPosition(band, current.position),
        area: band === "whole" ? undefined : areaFor(...box),
      });
    }
    cancelArea();
    if (same) {
      Navigation.CloseSideMenus();
      Router.NavigateToRunningApp?.(false);
      // Back to the panel, where the choice started.
      Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky);
    }
  }
  const [x, y, w, h] = box;
  const toggle = () => setResizing((v) => !v);
  const button = (name: string, action: () => void) => (
    <button
      type="button"
      key={name}
      tabIndex={-1}
      onPointerDown={(e) => e.preventDefault()}
      onClick={action}
      style={{
        background: "#30465b",
        color: "white",
        border: 0,
        borderRadius: 3,
        fontSize: 13,
        minHeight: 38,
        padding: "4px 8px",
      }}
    >
      {name}
    </button>
  );
  return (
    <Focusable
      preferredFocus
      noFocusRing
      tabIndex={0}
      style={{
        position: "fixed",
        inset: "40px 0 42px",
        paddingLeft: 116,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "#101923",
        color: "white",
        userSelect: "none",
      }}
      onOKActionDescription="Confirm"
      onCancelActionDescription="Cancel"
      onSecondaryActionDescription={resizing ? "Move" : "Resize"}
      onOptionsActionDescription="Whole screen"
      onOKButton={(e) => {
        e.stopPropagation();
        finish(true);
      }}
      onCancelButton={(e) => {
        e.stopPropagation();
        finish(false);
      }}
      onSecondaryButton={(e) => {
        e.stopPropagation();
        toggle();
      }}
      onOptionsButton={(e) => {
        e.stopPropagation();
        setBox(whole);
      }}
      onGamepadDirection={(e) => {
        e.preventDefault();
        e.stopPropagation();
        const { button, is_repeat } = e.detail;
        const step = is_repeat ? 3 : 1;
        const dx =
          button === GamepadButton.DIR_RIGHT ? step : button === GamepadButton.DIR_LEFT ? -step : 0;
        const dy =
          button === GamepadButton.DIR_DOWN ? step : button === GamepadButton.DIR_UP ? -step : 0;
        setBox((old) => (resizing ? resize(old, dx, dy) : move(old, dx, dy)));
      }}
    >
      <div
        ref={frame}
        style={{
          position: "relative",
          width,
          height,
          touchAction: "none",
          overflow: "hidden",
          backgroundColor: "#35495b",
          backgroundImage:
            "linear-gradient(#ffffff44 1px, transparent 1px),linear-gradient(90deg,#ffffff44 1px,transparent 1px)",
          backgroundSize: "33.333333% 33.333333%",
        }}
        onPointerDown={(e) => {
          if (drag.current || e.button !== 0) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          const start = point(e);
          const kind = (e.target as HTMLElement).dataset.kind ?? "draw";
          drag.current = { id: e.pointerId, start, box, kind };
          if (kind === "draw") setBox(draw(start, start));
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d || d.id !== e.pointerId) return;
          const p = point(e),
            dx = p[0] - d.start[0],
            dy = p[1] - d.start[1];
          setBox(
            d.kind === "draw"
              ? draw(d.start, p)
              : d.kind === "move"
                ? move(d.box, dx, dy)
                : resize(d.box, dx, dy, d.kind),
          );
        }}
        onLostPointerCapture={(e) => {
          if (drag.current?.id === e.pointerId) drag.current = undefined;
        }}
      >
        {value.picture && (
          <img
            alt=""
            draggable={false}
            src={value.picture}
            style={{ width: "100%", height: "100%", objectFit: "contain", pointerEvents: "none" }}
          />
        )}
        <div
          data-kind="move"
          style={{
            position: "absolute",
            left: `${x}%`,
            top: `${y}%`,
            width: `${w}%`,
            height: `${h}%`,
            boxShadow: "0 0 0 100vmax #020811a8, inset 0 0 0 2px #70e1ff",
            cursor: "move",
          }}
        >
          {["nw", "ne", "sw", "se"].map((c) => {
            const east = c.includes("e"),
              south = c.includes("s");
            const offsetX = east
              ? Math.min(0, (width * (100 - x - w)) / 100 - 18)
              : Math.max(0, 18 - (width * x) / 100);
            const offsetY = south
              ? Math.min(0, (height * (100 - y - h)) / 100 - 18)
              : Math.max(0, 18 - (height * y) / 100);
            return (
              <div
                key={c}
                data-kind={c}
                style={{
                  position: "absolute",
                  left: east ? "100%" : 0,
                  top: south ? "100%" : 0,
                  marginLeft: offsetX,
                  marginTop: offsetY,
                  width: 36,
                  height: 36,
                  transform: "translate(-50%,-50%)",
                  cursor: `${c}-resize`,
                  display: "grid",
                  placeItems: "center",
                }}
              >
                <div
                  style={{
                    pointerEvents: "none",
                    transform: `translate(${-offsetX}px,${-offsetY}px)`,
                    width: 16,
                    height: 16,
                    borderRadius: 2,
                    background: resizing && c === "se" ? "#ffc651" : "white",
                  }}
                />
              </div>
            );
          })}
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          top: "50%",
          transform: "translateY(-50%)",
          left: 0,
          width: 100,
          boxSizing: "content-box",
          display: "grid",
          gap: 6,
          background: "#101923ed",
          padding: 8,
          borderRadius: 5,
          fontSize: 14,
          textAlign: "center",
        }}
      >
        <strong>{resizing ? "Resize" : "Move"}</strong>
        <span>
          {w}% × {h}%
        </span>
        {button(resizing ? "Move" : "Resize", toggle)}
        {Object.entries(shapes).map(([name, shape]) => button(name, () => setBox(shape)))}
        {button("Confirm", () => finish(true))}
        {button("Cancel", () => finish(false))}
      </div>
    </Focusable>
  );
}
