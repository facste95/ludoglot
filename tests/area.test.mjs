import assert from "node:assert/strict";
import { test } from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import * as display from "../src/display.ts";
import { Controller } from "../src/session.ts";

const GAME = 620;
const CONFIG = { band: "whole", position: "top", delay: 0 };
const LISTENING = { active: true, text: "", message: "In ascolto" };
const SCENE = {
  ...LISTENING,
  blocks: [
    { text: "Apri il cancello", box: [0.1, 0.5, 0.3, 0.1] },
    { text: "Vai via", box: [0.6, 0.5, 0.3, 0.1] },
  ],
};

test("percentages become fractions of the screen", () => {
  assert.deepEqual(display.areaFor(25, 10, 50, 40), [0.25, 0.1, 0.5, 0.4]);
  assert.deepEqual(display.areaFor(0, 0, 100, 100), [0, 0, 1, 1]);
});

test("an area never leaves the screen or becomes empty", () => {
  const cases = [
    [80, 70, 50, 50],
    [-10, -10, 50, 50],
    [100, 100, 20, 20],
    [50, 50, 0, 0],
    [0, 0, 150, 150],
  ];
  for (const values of cases) {
    const [x, y, w, h] = display.areaFor(...values);
    const inside = x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= 1 && y + h <= 1;
    assert.ok(inside, `${values} became ${[x, y, w, h]}`);
  }
});

// Leaves two translated blocks on screen and the next heartbeat unanswered.
async function withPendingHeartbeat() {
  const pending = Promise.withResolvers();
  const replies = [SCENE, pending.promise];
  const controller = new Controller({
    start: async () => LISTENING,
    stop: async () => {},
    heartbeat: async (_id, hidden) => (hidden ? LISTENING : (replies.shift() ?? LISTENING)),
  });
  await controller.start(GAME, true, CONFIG);
  await controller.tick(GAME, false);
  assert.deepEqual(controller.snapshot().blocks, SCENE.blocks);
  return { controller, answer: pending.resolve, pendingTick: controller.tick(GAME, false) };
}

test("opening a menu hides every block at once", async () => {
  const { controller, answer, pendingTick } = await withPendingHeartbeat();
  const shown = [];
  controller.subscribe(() => shown.push(controller.snapshot().blocks ?? []));
  const menuTick = controller.tick(GAME, true);
  assert.deepEqual(shown[0], []);
  answer(LISTENING);
  await Promise.all([pendingTick, menuTick]);
});

test("a reply to the menu heartbeat cannot show blocks", async () => {
  const replies = [SCENE, SCENE];
  const controller = new Controller({
    start: async () => LISTENING,
    stop: async () => {},
    heartbeat: async () => replies.shift(),
  });
  await controller.start(GAME, true, CONFIG);
  await controller.tick(GAME, false);
  await controller.tick(GAME, true);
  await settle();
  assert.deepEqual(controller.snapshot().blocks ?? [], []);
});

test("even long translations keep the original bounds inside a custom area", () => {
  assert.deepEqual(display.labelBounds([0.25, 0.1, 0.5, 0.04]), {
    left: "25%",
    top: "10%",
    width: "50%",
    height: "4%",
  });
});
test("the overlay acknowledges two paints and cancels a late paint", () => {
  const frames = new Map();
  let id = 0,
    clear = false;
  const view = {
    requestAnimationFrame: (cb) => {
      frames.set(++id, cb);
      return id;
    },
    cancelAnimationFrame: (n) => frames.delete(n),
  };
  const paint = () => {
    const pending = [...frames.values()];
    frames.clear();
    for (const cb of pending) cb();
  };
  const stop = display.afterClear(view, (v) => {
    clear = v;
  });
  paint();
  assert.equal(clear, false);
  paint();
  assert.equal(clear, true);
  stop();
  assert.equal(clear, false);
  const cancel = display.afterClear(view, (v) => {
    clear = v;
  });
  paint();
  cancel();
  paint();
  assert.equal(clear, false);
});
test("the preview corrects low contrast and rejects incomplete colours", () => {
  const look = display.labelLook({ color: "#fefefe", background: "#ffffff", font: "serif" });
  assert.equal(look.color, "#000");
  assert.equal(look.fontFamily, "serif");
  assert.equal(display.labelLook({ background: "#123" }).background, "#0c111a");
});

test("a manual command survives a busy heartbeat once and never crosses game changes", async () => {
  const pulses = [];
  const ctl = new Controller({
    start: async () => LISTENING,
    stop: async () => {},
    heartbeat: async (_id, hidden, shot) => {
      pulses.push(shot);
      return { ...LISTENING, canSnap: !hidden };
    },
  });
  await ctl.start(GAME, true, { ...CONFIG, manual: true });
  ctl.requestPage(true);
  await ctl.tick(GAME, true);
  await ctl.tick(GAME, false);
  await ctl.tick(GAME, false);
  await ctl.tick(GAME, false);
  assert.deepEqual(pulses, [false, false, true, false]);
  ctl.requestPage();
  await ctl.tick(GAME, true);
  await ctl.tick(GAME, false);
  await ctl.tick(GAME, false);
  ctl.requestPage();
  await ctl.tick(GAME + 1, false);
  assert.equal(pulses.filter(Boolean).length, 1);
});
test("a button chord must be released before another request and cannot mix controllers", () => {
  const chord = display.chord("upper");
  assert.equal(chord(0, 44, true), false);
  assert.equal(chord(1, 45, true), false);
  assert.equal(chord(0, 45, true), true);
  assert.equal(chord(0, 45, true), false);
  assert.equal(chord(0, 44, false), false);
  assert.equal(chord(0, 44, true), true);
  assert.equal(chord(0, 45, false), false);
  assert.equal(chord(0, 34, true), false);
  assert.equal(chord(0, 45, true), false);
});

test("custom ink and opacity apply only to the selected part of the overlay", () => {
  const appearance = { background: "#ffffff", color: "#fefefe", opacity: 40, customInk: true };
  const look = display.labelLook(appearance);
  assert.equal(look.color, "#fefefe");
  assert.equal(look.background, "#ffffff66");
  assert.equal(look.opacity, undefined);
  assert.equal(display.labelLook({ opacity: 0 }).background, "#0c111a00");
  assert.equal(display.labelLook({ opacity: 101 }).background, "#0c111a");
});

test("a combination conflicts with an equivalent, a shorter and a longer one", () => {
  assert.equal(display.overlapping("upper", { device: "evdev", keys: [549, 548] }), true);
  assert.equal(display.overlapping([1, 4], { device: "evdev", keys: [544, 305] }), true);
  assert.equal(display.overlapping([1], { device: "evdev", keys: [1] }), false);
  assert.equal(display.overlapping([30], [30, 3]), true);
  assert.equal(display.overlapping([30, 2], [30, 3]), false);
  assert.equal(display.overlapping("panel", []), false);
});

test("16:10 picker geometry stays inside either viewport and anchors each corner", async () => {
  const { fit, move, resize, draw } = await import("../src/geometry.ts");
  assert.deepEqual(fit(854, 452), [723.2, 452]);
  assert.deepEqual(fit(640, 600), [640, 400]);
  const box = [10, 20, 80, 60];
  assert.deepEqual(move(box, 200, -50), [20, 0, 80, 60]);
  assert.deepEqual(resize(box, -100, 100, "sw"), [0, 20, 90, 80]);
  assert.deepEqual(resize(box, 100, -100, "ne"), [10, 0, 90, 80]);
  assert.deepEqual(resize(box, 90, 90, "nw"), [85, 75, 5, 5]);
  assert.deepEqual(resize(box, -100, -100), [10, 20, 5, 5]);
  assert.deepEqual(draw([99, 98], [100, 99]), [95, 95, 5, 5]);
  assert.deepEqual(draw([70, 80], [-1, -5]), [0, 0, 70, 80]);
});
