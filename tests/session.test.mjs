import assert from "node:assert/strict";
import { test } from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { Controller } from "../src/session.ts";

const GAME = 620;
const CONFIG = { band: "bottom", position: "top", delay: 0 };
const LISTENING = { active: true, text: "", message: "In ascolto" };
const SUBTITLE = { ...LISTENING, text: "Non aprire quella porta" };

const backend = (overrides) => ({
  start: async () => LISTENING,
  stop: async () => {},
  heartbeat: async () => LISTENING,
  ...overrides,
});

// Leaves a subtitle on screen and the next heartbeat unanswered.
async function withPendingHeartbeat() {
  const pending = Promise.withResolvers();
  const replies = [SUBTITLE, pending.promise];
  const controller = new Controller(
    backend({ heartbeat: async (_id, hidden) => (hidden ? LISTENING : replies.shift()) }),
  );
  await controller.start(GAME, true, CONFIG);
  await controller.tick(GAME, false);
  assert.equal(controller.snapshot().text, SUBTITLE.text);
  return { controller, answer: pending.resolve, pendingTick: controller.tick(GAME, false) };
}

test("opening a menu hides the subtitle while a heartbeat is still pending", async () => {
  const { controller } = await withPendingHeartbeat();
  void controller.tick(GAME, true);
  await settle();
  assert.equal(controller.snapshot().text, "");
});

test("a heartbeat answered after the menu opened does not show its subtitle", async () => {
  const { controller, answer, pendingTick } = await withPendingHeartbeat();
  const menuTick = controller.tick(GAME, true);
  answer({ ...SUBTITLE, text: "Battuta precedente al menu" });
  await Promise.all([pendingTick, menuTick]);
  assert.equal(controller.snapshot().text, "");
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
  assert.deepEqual(controller.snapshot(), { active: false, text: "", message: "Avvio non riuscito" });
});
