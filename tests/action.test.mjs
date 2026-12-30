import assert from "node:assert/strict";
import { test } from "node:test";
import { nextAction, small } from "../src/action.ts";
import { pair } from "../src/preferences.ts";

// A game is open and everything is ready, except the confirmation of the player.
const READY = {
  active: false,
  message: "",
  blocked: "",
  progress: undefined,
  download: undefined,
  failure: "",
  setup: "",
  game: true,
  consent: true,
  offline: false,
};
const DOWNLOAD = { name: "Hy-MT3 1.8B", needed: 1_386_000_000, free: 40_000_000_000 };
const next = (state) => nextAction({ ...READY, ...state });

test("a missing model is downloaded from the main button, if there is room for it", () => {
  // Nothing else has to be ready: not the game, not the confirmation.
  const action = next({ download: DOWNLOAD, game: false });
  assert.equal(action.kind, "download");
  assert.equal(action.label, "Download Hy-MT3 1.8B");
  assert.match(action.description, /1\.4 GB/);
  assert.equal(action.disabled, false);

  const full = next({ download: { ...DOWNLOAD, free: 900_000_000 } });
  assert.equal(full.disabled, true);
  assert.match(full.description, /not enough space.*1\.4 GB.*900 MB/i);
});

test("a small missing part has its own name", () => {
  assert.equal(small(undefined, "Japanese"), undefined);
  assert.equal(small({}, "Japanese"), undefined);
  const engine = { ...DOWNLOAD, needed: 164_000_000, small: small({ lacks: "engine" }, "English") };
  assert.equal(next({ download: engine }).label, "Update the engine");
  assert.match(next({ download: engine }).description, /^Your model stays\. 164 MB/);
  assert.equal(next({ download: engine, failure: "Offline." }).label, "Try again · Hy-MT3 1.8B");
  const reader = { ...DOWNLOAD, needed: 2_471_260, small: small({ lacks: "reader" }, "Japanese") };
  assert.equal(next({ download: reader }).label, "Download Japanese");
  assert.match(next({ download: reader }).description, /reads Japanese on the screen\. 3 MB/);
});

test("the two languages are never the same", () => {
  const now = { source: "en", target: "it" };
  assert.deepEqual(pair(now, { source: "ja" }), { source: "ja" });
  assert.deepEqual(pair(now, { target: "fr" }), { target: "fr" });
  assert.deepEqual(pair(now, { source: "it" }), { source: "it", target: "en" });
  assert.deepEqual(pair(now, { target: "en" }), { source: "it", target: "en" });
});

test("a running download shows its progress and can be canceled", () => {
  for (const progress of [0, 0.4]) {
    const action = next({ download: DOWNLOAD, progress });
    assert.equal(action.kind, "cancel");
    assert.equal(action.label, `Cancel · ${progress * 100}%`);
    assert.equal(action.disabled, false);
  }
});

test("a download that failed says why and can be tried again", () => {
  const failure = "Download interrupted. Check the network, permissions and disk space.";
  const action = next({ download: DOWNLOAD, failure });
  assert.equal(action.kind, "download");
  assert.match(action.label, /try again/i);
  assert.ok(action.description.includes(failure));
  assert.equal(action.disabled, false);
});

test("what only Model can solve is explained and opens Model", () => {
  const setup = "Check the service, endpoint, model and key.";
  const action = next({ setup, consent: false });
  assert.deepEqual(action, {
    kind: "model",
    label: "Go to Model",
    description: setup,
    disabled: false,
  });
});

test("Start waits for everything the player has to do first", () => {
  const waiting = [
    [{ offline: false }, /./],
    [{ consent: false }, /Allow text sharing/],
    [{ game: false }, /Open an offline game/],
    // Not even a download goes before a part of Steam that is missing.
    [{ blocked: "Steam overlay unavailable", download: DOWNLOAD }, /^Steam overlay unavailable$/],
  ];
  for (const [state, reason] of waiting) {
    const action = next({ offline: true, ...state });
    const about = JSON.stringify(state);
    assert.deepEqual([action.kind, action.label, action.disabled], ["start", "Start", true], about);
    assert.match(action.description, reason, about);
  }
  const ready = next({ offline: true });
  assert.deepEqual([ready.kind, ready.label, ready.disabled], ["start", "Start", false]);
});

test("a running session can always be stopped", () => {
  const troubles = {
    blocked: "Reconnecting to catalog…",
    download: DOWNLOAD,
    setup: "Check the key.",
  };
  for (const state of [{}, troubles, { progress: 0.4 }, { game: false }]) {
    const action = next({ ...state, active: true, message: "Close the Steam menus" });
    assert.deepEqual(action, {
      kind: "stop",
      label: "Stop",
      description: "Close the Steam menus",
      disabled: false,
    });
  }
});
