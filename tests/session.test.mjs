import assert from "node:assert/strict";
import { test } from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { Controller, lastReading } from "../src/session.ts";

for (const [phase, expected] of [
  ["empty", /no text detected/i],
  ["filtered", /1 line detected.*no translatable text/i],
  ["stabilizing", /text.*changing/i],
  ["translating", /paused while translating/i],
  ["retry", /paused.*retry/i],
  ["failed", /failed/i],
]) {
  test(`opening the menu explains the last ${phase} reading`, () => {
    const raw = phase === "empty" ? 0 : 1;
    const kept = ["empty", "filtered"].includes(phase) ? 0 : 1;
    assert.match(lastReading({ phase, raw, kept, shown: 0 }), expected);
  });
}

const GAME = 620;
const CONFIG = { band: "bottom", position: "top", delay: 0 };
const LISTENING = { active: true, text: "", message: "Listening" };
const SUBTITLE = { ...LISTENING, text: "Non aprire quella porta" };

const backend = (overrides) => ({
  start: async () => LISTENING,
  stop: async () => {},
  heartbeat: async () => LISTENING,
  ...overrides,
});

// Leaves a subtitle on screen and the next heartbeat unanswered.
async function withPendingHeartbeat(overrides) {
  const pending = Promise.withResolvers();
  const replies = [SUBTITLE, pending.promise];
  const hiddenSent = [];
  const heartbeat = async (_id, hidden) => {
    hiddenSent.push(hidden);
    return hidden ? LISTENING : (replies.shift() ?? LISTENING);
  };
  const controller = new Controller(backend({ heartbeat, ...overrides }));
  await controller.start(GAME, true, CONFIG);
  await controller.tick(GAME, false);
  assert.equal(controller.snapshot().text, SUBTITLE.text);
  const pendingTick = controller.tick(GAME, false);
  return { controller, hiddenSent, answer: pending.resolve, pendingTick };
}

test("a repeated status keeps the same snapshot, but still reaches the listeners", async () => {
  const block = { text: "Porta", box: [0.1, 0.1, 0.2, 0.1] };
  const page = () => ({ ...LISTENING, blocks: [{ ...block }] });
  const controller = new Controller(backend({ heartbeat: async () => page() }));
  await controller.start(GAME, true, CONFIG);
  await controller.tick(GAME, false);
  let calls = 0;
  controller.subscribe(() => calls++);
  const shown = controller.snapshot();
  await controller.tick(GAME, false);
  assert.equal(controller.snapshot(), shown);
  assert.equal(calls, 1);
  block.text = "Finestra";
  await controller.tick(GAME, false);
  assert.equal(controller.snapshot().blocks[0].text, "Finestra");
});

test("opening a menu hides the subtitle while a heartbeat is still pending", async () => {
  const { controller, answer, pendingTick } = await withPendingHeartbeat();
  const menuTick = controller.tick(GAME, true);
  await settle();
  assert.equal(controller.snapshot().text, "");
  answer(LISTENING);
  await Promise.all([pendingTick, menuTick]);
});

test("a heartbeat answered after the menu opened does not show its subtitle", async () => {
  const { controller, answer, pendingTick } = await withPendingHeartbeat();
  const menuTick = controller.tick(GAME, true);
  answer({ ...SUBTITLE, text: "Battuta precedente al menu" });
  await Promise.all([pendingTick, menuTick]);
  assert.equal(controller.snapshot().text, "");
});

test("a menu opened and closed during a pending heartbeat never brings its subtitle back", async () => {
  const { controller, answer, pendingTick } = await withPendingHeartbeat();
  const shown = [];
  const menuTicks = [controller.tick(GAME, true), controller.tick(GAME, false)];
  controller.subscribe(() => shown.push(controller.snapshot().text));
  answer({ ...SUBTITLE, text: "Battuta precedente al menu" });
  await Promise.all([pendingTick, ...menuTicks]);
  await settle();
  assert.deepEqual(shown.filter(Boolean), []);
});

test("opening a menu tells the backend at once while a heartbeat is still pending", async () => {
  const { controller, hiddenSent, answer, pendingTick } = await withPendingHeartbeat();
  const menuTick = controller.tick(GAME, true);
  await settle();
  assert.equal(hiddenSent.at(-1), true);
  answer(LISTENING);
  await Promise.all([pendingTick, menuTick]);
});

test("a heartbeat unanswered for 1.5 s stops the session", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const stop = t.mock.fn(async () => {});
  const { controller } = await withPendingHeartbeat({ stop });
  t.mock.timers.tick(1500);
  await settle();
  assert.equal(controller.snapshot().active, false);
  assert.equal(stop.mock.callCount(), 1);
});

test("a late stop error leaves a new area edit intact", async () => {
  const stopping = Promise.withResolvers();
  const controller = new Controller(backend({ stop: () => stopping.promise }));
  await controller.start(GAME, true, CONFIG);
  controller.stop();
  const guide = { game: GAME, box: [10, 5, 80, 60] };
  controller.preview(guide);
  stopping.reject(new Error("stop failed"));
  await settle();
  assert.deepEqual(controller.snapshot().guide, guide);
  assert.match(controller.snapshot().message, /stopped/u);
});

test("a stop that fails late leaves the next session running", async () => {
  const stopping = Promise.withResolvers();
  const controller = new Controller(backend({ stop: () => stopping.promise }));
  await controller.start(GAME, true, CONFIG);
  controller.stop();
  const restarted = controller.start(GAME, true, CONFIG);
  await settle();
  stopping.reject(new Error("stop failed"));
  await restarted;
  await settle();
  assert.deepEqual(controller.snapshot(), LISTENING);
});

test("a failed start keeps its reason when the cleanup stop fails too", async () => {
  const fail = async () => {
    throw new Error("backend unavailable");
  };
  const controller = new Controller(backend({ start: fail, stop: fail }));
  await controller.start(GAME, true, CONFIG);
  await settle();
  assert.deepEqual(controller.snapshot(), { active: false, text: "", message: "Could not start" });
});

test("a start that fails after a menu closed and reopened still stops the session", async (t) => {
  const starting = Promise.withResolvers();
  const stop = t.mock.fn(async () => {});
  const controller = new Controller(backend({ start: () => starting.promise, stop }));
  const started = controller.start(GAME, true, CONFIG);
  const ticks = [controller.tick(GAME, false), controller.tick(GAME, true)];
  await settle();
  starting.reject(new Error("backend unavailable"));
  await Promise.all([started, ...ticks]);
  await settle();
  assert.deepEqual(controller.snapshot(), { active: false, text: "", message: "Could not start" });
  assert.equal(stop.mock.callCount(), 1);
});

test("suspending hides immediately and stale heartbeats cannot undo it", async () => {
  const switches = [];
  const { controller, answer, pendingTick } = await withPendingHeartbeat({
    suspend: async (on) => {
      switches.push(on);
      return true;
    },
  });
  const hiding = controller.suspend(true);
  assert.equal(controller.snapshot().text, "");
  answer(SUBTITLE);
  await Promise.all([hiding, pendingTick]);
  assert.equal(controller.snapshot().suspended, true);
  assert.equal(controller.snapshot().text, "");
  await controller.suspend(false);
  assert.deepEqual(switches, [true, false]);
});

test("on input clears a visible page immediately and only sends a press once", async () => {
  const sent = [];
  const ctl = new Controller(
    backend({
      heartbeat: async (_id, _menu, _snap, press) => {
        sent.push(press);
        return press ? LISTENING : { ...LISTENING, blocks: [{ text: "Shown" }] };
      },
    }),
  );
  await ctl.start(GAME, true, { ...CONFIG, onInput: true });
  await ctl.tick(GAME, false);
  ctl.press();
  assert.deepEqual(ctl.snapshot().blocks, []);
  await ctl.tick(GAME, false);
  await ctl.tick(GAME, false);
  assert.deepEqual(sent, [false, true, false]);
});
