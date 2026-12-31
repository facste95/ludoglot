import assert from "node:assert/strict";
import { test } from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import manifest from "../package.json" with { type: "json" };
import { layout } from "./layout.mjs";
import { AREA, event, ship, words } from "./steam.mjs";

test("glossary isolates rules, learned entries and proposals when confirming and deleting", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  view.dictionary = {
    rules: { Avery: "Avery", Gate: "Porta", Vale: "Valle", Wolf: "Lupo" },
    automatic: ["Gate", "Vale", "Wolf"],
  };
  plugin.content.props.controller.picks = {
    game: 123,
    source: "en",
    target: "it",
    terms: { Vale: "Valle", Lake: "Lago" },
  };
  await render();
  await field.open("Words");
  const options = () => field("Rule").rgOptions.map((o) => o.data);
  const select = async (group) => {
    field("List").onChange({ data: group });
    await render();
  };
  assert.deepEqual(options(), ["", "Avery"]);
  await select("model");
  assert.deepEqual(options(), ["Gate", "Vale", "Wolf"]);
  field("Save as my rule").onClick();
  await render();
  assert.deepEqual(view.saved, [123, "it", view.dictionary.rules, ["Vale", "Wolf"], "en"]);
  assert.deepEqual(options(), ["", "Avery", "Gate"]);
  await select("model");
  field("English text").onChange({ target: { value: "Village" } });
  field("Fixed translation").onChange({ target: { value: "Borgo" } });
  view.rejectSave = true;
  await render();
  field("Save as my rule").onClick();
  await render();
  assert.equal(field("English text").value, "Village");
  assert.match(field("Save as my rule").description, /Could not save/);
  view.rejectSave = false;
  field("Save as my rule").onClick();
  await render();
  assert.deepEqual(view.saved.slice(2), [
    { Avery: "Avery", Gate: "Porta", Village: "Borgo", Wolf: "Lupo" },
    ["Wolf"],
    "en",
  ]);
  await select("proposals");
  assert.deepEqual(options(), ["Lake"]);
  assert.equal(field("Delete rule"), undefined);
  field("Keep original").onChange(true);
  await render();
  field("Save as my rule").onClick();
  await render();
  assert.equal(view.saved[2].Lake, "Lake");
  await field.panel();
  await field.open("Words");
  assert.ok(options().includes("Lake"));
  assert.deepEqual(view.saved[3], ["Wolf"]);
  await select("model");
  field("Delete rule").onClick();
  await render();
  assert.deepEqual(view.saved.slice(2), [
    { Avery: "Avery", Gate: "Porta", Village: "Borgo", Lake: "Lake" },
    [],
    "en",
  ]);
});

test("renaming a proposal consumes it only after a successful save", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const controller = plugin.content.props.controller;
  controller.picks = {
    game: 123,
    source: "en",
    target: "it",
    terms: { Lake: "Lago", Shears: "Cesoie" },
  };
  await render();
  await field.open("Words");
  field("List").onChange({ data: "proposals" });
  await render();
  field("English text").onChange({ target: { value: "Lake Shore" } });
  await render();
  view.rejectSave = true;
  field("Save as my rule").onClick();
  await render();
  assert.ok(controller.picks.terms.Lake);
  view.rejectSave = false;
  field("Save as my rule").onClick();
  await render();
  await field.panel();
  await field.open("Words");
  field("List").onChange({ data: "proposals" });
  await render();
  assert.deepEqual(
    field("Rule").rgOptions.map((o) => o.data),
    ["Shears"],
  );
});

test("a proposal entered by hand stays consumed across remount and deletion", async (t) => {
  const { field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  plugin.content.props.controller.picks = {
    game: 123,
    source: "en",
    target: "it",
    terms: { Lake: "Lago" },
  };
  const reopen = async () => {
    await field.panel();
    await field.open("Words");
  };
  await render();
  await field.open("Words");
  field("English text").onChange({ target: { value: " lake " } });
  await render();
  field("Save rule").onClick();
  await render();
  await reopen();
  field("Rule").onChange({ data: "lake" });
  await render();
  field("Delete rule").onClick();
  await render();
  await reopen();
  assert.deepEqual(
    field("List").rgOptions.map((o) => o.data),
    ["mine"],
  );
});

test("glossary changes clear drafts and save only to the selected profile and language", async (t) => {
  const { field, plugin, render, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  plugin.content.props.controller.picks = {
    game: 456,
    source: "en",
    target: "it",
    terms: { Crown: "Corona" },
  };
  const proposed = () => field("List").rgOptions.some((o) => o.data === "proposals");
  view.dictionary = { rules: { Sword: "Spada" }, automatic: ["Sword"] };
  await render();
  await field.open("Words");
  field("List").onChange({ data: "model" });
  await render();
  assert.equal(proposed(), false);
  field("English text").onChange({ target: { value: "Bow" } });
  view.dictionary = { rules: { Key: "Chiave" }, automatic: ["Key"] };
  field("Glossary profile").onChange({ data: 456 });
  await render();
  assert.equal(field("English text").value, "");
  field("List").onChange({ data: "model" });
  await render();
  field("Save as my rule").onClick();
  await render();
  assert.equal(proposed(), true);
  assert.deepEqual(view.saved, [456, "it", { Key: "Chiave" }, [], "en"]);
  view.dictionary = undefined;
  await field.panel();
  field("Translate to").onChange({ data: "fr" });
  await render();
  await field.open("Words");
  assert.equal(proposed(), false);
  assert.deepEqual(
    field("Rule").rgOptions.map((o) => o.data),
    ["", "Guild"],
  );
  await switchGame(456);
  assert.equal(field("English text").value, "");
  field("Glossary profile").onChange({ data: 0 });
  await render();
  assert.equal(field("Rule"), undefined);
});

test("modes group only the effective providers, their options and timing", async (t) => {
  const { field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  const set = async (label, value) => {
    field(label).onChange(value);
    await render();
  };

  await field.open("Model");
  assert.match(field.current("Translation"), /Hy-MT3 1\.8B/);
  assert.match(field.current("Context"), /\bOff\b/);
  assert.equal(field("Remember the dialogue"), undefined);
  await field.open("Reading");
  await set("Advanced", true);
  assert.ok(field("OCR · interval (ms)"));
  assert.equal(field("Context · timeout (s)"), undefined);
  await field.panel();
  field("Manual").onClick();
  await render();
  await field.open("Reading");
  await set("Advanced", true);
  assert.equal(field("OCR · interval (ms)"), undefined);
  assert.ok(field("OCR · timeout (s)"));
  assert.ok(field("Translation · timeout (s)"));
  await field.open("Model");
  await field.choose("Context", "Qwen3 0.6B");
  // Hy-MT3 cannot read the notes, so the second model checks its dialogue.
  assert.match(field("Remember the dialogue").description, /checks the dialogue/);
  assert.equal(field("Remember the dialogue").checked, true);
  await field.open("Reading");
  await set("Advanced", true);
  assert.ok(field("Context · interval (ms)"));
  await field.open("Model");
  await field.choose("Translation", "Qwen3 0.6B");
  assert.doesNotMatch(field("Remember the dialogue").description, /checks the dialogue/);
  assert.equal(field("Accept names automatically").disabled, true);
  await field.open("Reading");
  await set("Advanced", true);
  assert.ok(field("Context · interval (ms)"));
  await field.open("Model");
  await set("Remember the dialogue", false);
  await field.open("Reading");
  await set("Advanced", true);
  assert.equal(field("Context · interval (ms)"), undefined);
  await field.open("Model");
  await set("Suggest names", true);
  assert.equal(field("Accept names automatically").disabled, false);
  await field.open("Reading");
  await set("Advanced", true);
  assert.ok(field("Context · interval (ms)"));
  await field.open("Model");
  await field.choose("Context", "Combine with translation");
  await field.open("Reading");
  await set("Advanced", true);
  assert.equal(field("Context · timeout (s)"), undefined);
  await field.open("Model");
  assert.ok(field("Remember the dialogue"));
  await field.panel();
  await set("Translate to", { data: "fr" });
  await field.open("Model");
  assert.match(field.current("Translation"), /Qwen3 0\.6B/);
});

test("a single model restores the other roles and asks for the consent again", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  await render();
  await field.open("Model");
  await field.choose("Translation", "Google Gemini");
  field("One model for everything").onChange(true);
  await render();
  assert.ok(field("Remember the dialogue"));
  const context = view.elements.find((e) => e.label === "Context");
  assert.ok(!context || context.props.disabled, "nothing to choose apart");
  await field.panel();
  field("Allow text sharing for this session").onChange(true);
  await render();
  await field.open("Model");
  field("One model for everything").onChange(false);
  await render();
  await field.panel();
  assert.equal(field("Allow text sharing for this session").checked, false);
  await field.open("Model");
  assert.equal(field("Remember the dialogue"), undefined);
});

test("a saved custom interval stays selectable and a preset changes the effective timings", async (t) => {
  const { field, plugin, render, settings } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.options = { timing: { ocr: [375, 11] } };
  await render();
  await field.open("Reading");
  const when = () => field("Pace");
  const preset = async (data) => {
    await field.open("Reading");
    field(data ? "Automatic" : "Manual").onClick();
    await render();
    if (!data) return assert.equal(when(), undefined);
    when().onChange({ data });
    await render();
    assert.equal(when().selectedOption, data);
  };
  const timings = async () => {
    await field.open("Reading");
    if (!field("Advanced").checked) field("Advanced").onChange(true);
    await render();
  };
  assert.equal(when().selectedOption, -1);
  await timings();
  assert.ok(field("OCR · interval (ms)").rgOptions.some((v) => v.data === 375));
  assert.ok(field("OCR · timeout (s)").rgOptions.some((v) => v.data === 11));
  await preset(0);
  field("Automatic").onClick();
  await render();
  assert.ok(when().rgOptions.some((v) => v.data === -1));
  await preset(-1);
  await timings();
  assert.equal(field("OCR · interval (ms)").selectedOption, 375);
  assert.equal(field("OCR · timeout (s)").selectedOption, 11);
  await preset(1000);
  await timings();
  assert.equal(field("OCR · interval (ms)").selectedOption, 1000);
  assert.equal(field("Translation · interval (ms)").selectedOption, 1500);
  await preset(0);
  await field.open("Keys");
  assert.ok(field("Translate"));
  await preset(250);
  await field.open("Keys");
  assert.equal(field("Translate"), undefined);
});

test("the appearance of a game reaches the session", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  settings.options = { baseStyle: { font: "serif", size: 24 } };
  await render();
  await field.open("Model");
  await field.choose("Translation", "Codex CLI · OpenAI");
  await field.panel();
  field("Allow text sharing for this session").onChange(true);
  field("Confirm offline play").onChange(true);
  await render();
  field("Start").onClick();
  await render();
  assert.deepEqual(view.started.ai.baseStyle, { font: "serif", size: 24 });
  assert.deepEqual(view.started.ai.story, ["context"]);
});

test("reloading saved settings also drops the discarded providers", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  await field.choose("Context", "Codex CLI · OpenAI");
  view.fail = "profile";
  await field.panel();
  field("Translate to").onChange({ data: "fr" });
  await render();
  view.fail = undefined;
  field("Reload saved profile").onClick();
  await render();
  assert.equal(field("Allow text sharing for this session"), undefined);
  await field.open("Model");
  assert.match(field.current("Context"), /\bOff\b/);
});

test("the preset describes visible timings while preserving hidden custom values", async (t) => {
  const { field, plugin, render, settings } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.options = { timing: { analysis: [4123, 60] } };
  await render();
  await field.open("Reading");
  assert.equal(field("Pace").selectedOption, 500);
  await field.open("Model");
  await field.choose("Context", "Qwen3 0.6B");
  await field.open("Reading");
  assert.equal(field("Pace").selectedOption, -1);
  field("Advanced").onChange(true);
  await render();
  assert.equal(field("Context · interval (ms)").selectedOption, 4123);
});

test("a delayed profile cannot inherit a different game's language or settings", async (t) => {
  const { contexts, delayed, field, plugin, pulses, render, settings, switchGame, ticks, view } =
    await ship(t);
  try {
    await render();
    assert.ok(field("Fixture"));
    assert.equal(field("Translate to").rgOptions.length, 11);
    await field.open("Model");
    assert.ok(field(`Ludoglot ${manifest.version}`));
    await field.list("Translation");
    assert.equal(field.choices().filter(({ text }) => /\bOffline\b/.test(text)).length, 3);
    await field.panel();
    assert.equal(field("Start").disabled, true);
    field("Translate to").onChange({ data: "fr" });
    await render();
    DFL.Router.MainRunningApp = { appid: 456, display_name: "B" };
    for (const tick of ticks) tick();
    await render();
    assert.equal(field("Translate to").selectedOption, "ja");
    view.slow = true;
    DFL.Router.MainRunningApp = { appid: 123, display_name: "A" };
    for (const tick of ticks) tick();
    await render();
    await field.open("Reading");
    field("Wait 5 seconds")?.onChange(true);
    delayed.resolve();
    await render();
    await field.panel();
    assert.equal(field("Translate to").selectedOption, "fr");
    await field.open("Reading");
    assert.equal(field("Pace").selectedOption, 500);
    assert.equal(field("Choose area").description, "Entire screen");
    await field.panel();
    field("Manual").onClick();
    await render();
    await field.open("Keys");
    assert.equal(field("Translate").selectedOption, "upper");
    field("Translate").onChange({ data: "lower" });
    await render();
    assert.equal(field("Translate").selectedOption, "lower");
    await field.open("Words");
    assert.ok(field("Rule").rgOptions.some((r) => r.data === "Guild"));
    await field.open("Model");
    await field.choose("Translation", "Google Gemini");
    field("API key").onChange({ target: { value: "synthetic" } });
    await render();
    const consent = "Allow text sharing for this session";
    await field.panel();
    field(consent).onChange(true);
    await render();
    await field.open("Reading");
    t.mock.timers.enable({ apis: ["setTimeout"] });
    field("Choose area").onClick();
    await render();
    await field.panel();
    assert.equal(field(consent).checked, false);
    assert.equal(field("Confirm offline play").disabled, true);
    assert.match(field("Start").description, /Confirm or cancel/);
    assert.doesNotMatch(field("Start").description, /in Screen/, "there are no tabs any more");
    await pickerOpen({ render, t, view });
    field.pad().onOKButton(event());
    t.mock.timers.reset();
    await field.panel();
    assert.equal(field("Confirm offline play").description, "Read the selected area");
    await field.open("Model");
    for (const [key, list] of Object.entries(contexts)) {
      for (const hook of list) hook?.cleanup?.();
      delete contexts[key];
    }
    await render();
    assert.equal(field("API key").value, "synthetic");
    assert.equal(field("API key").type, "password");
    assert.ok(!JSON.stringify([...plugin.content.props.controller.drafts]).includes("synthetic"));
    await switchGame(456);
    assert.match(field.current("Translation"), /Hy-MT3 1\.8B/);
    await field.choose("Translation", "Codex CLI · OpenAI");
    await switchGame(123);
    assert.match(field.current("Translation"), /Google Gemini/);
    // The key belongs to the service, and the consent to the game.
    assert.equal(field("API key").value, "synthetic");
    await field.panel();
    assert.equal(field(consent).checked, false);
    await switchGame(456);
    await field.open("Model");
    assert.match(field.current("Translation"), /Codex CLI/);
    await field.panel();
    assert.equal(field(consent).checked, false);
    const ctl = plugin.content.props.controller;
    await ctl.start(456, true, { ...settings, band: "whole", manual: true, shortcut: "lower" });
    view.focusEvent({ focusedApp: { appid: 456 } });
    await settle();
    assert.deepEqual(pulses, [false]);
    view.diag = { phase: "filtered", raw: 2, kept: 0, shown: 0 };
    view.focusEvent({ focusedApp: { appid: 0 } });
    await render();
    assert.match(field("Stop").description, /Close the Steam menus/);
    const outcome = () => view.elements.find((el) => el.props.role === "status")?.props.children;
    assert.match(outcome() ?? "", /2 lines.*no translatable text/i);
    const action = "Translate when the menu closes";
    field(action).onClick();
    await render();
    assert.equal(field(action).disabled, true);
    assert.equal(pulses.filter(Boolean).length, 0);
    view.focusEvent({ focusedApp: { appid: 456 } });
    await settle();
    await ctl.tick(456, false);
    await ctl.tick(456, false);
    assert.equal(pulses.filter(Boolean).length, 1);
    view.diag = { phase: "ready", raw: -1, kept: 2, shown: 1 };
    await ctl.tick(456, true);
    await render();
    assert.equal(outcome(), undefined, "invalid telemetry does not create an empty row");
    view.diag = { phase: "ready", raw: 3, kept: 2, shown: 1 };
    await ctl.tick(456, true);
    await render();
    assert.match(outcome() ?? "", /1 of 2/);
    ctl.stop();
    await render();
    assert.equal(outcome(), undefined, "a stopped session leaves no live outcome");
  } finally {
    for (const list of Object.values(contexts)) for (const hook of list) hook?.cleanup?.();
    plugin.onDismount();
    assert.equal(plugin.content.props.controller.connections, undefined);
  }
});

/** Wait until the area can be drawn, which takes a moment for the menu to close. */
async function pickerOpen({ render, t, view }) {
  for (let n = 0; n < 8 && view.path !== AREA; n++) {
    t.mock.timers.tick(250);
    await render();
  }
  assert.equal(view.path, AREA);
}
async function editing(t, { busy = false, picture = "" } = {}) {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const app = await ship(t);
  const { view, field, render, plugin } = app;
  t.after(() => plugin.onDismount());
  view.busy = busy;
  view.picture = picture;
  await render();
  const edit = async () => {
    await field.open("Reading");
    view.calls = [];
    field("Choose area").onClick();
    assert.ok(!view.calls.includes("picture"));
    await pickerOpen({ render, t, view });
  };
  const box = () => {
    const style = view.picker.find((n) => n.props["data-kind"] === "move")?.props.style;
    return style
      ? [style.left, style.top, style.width, style.height].map(Number.parseFloat)
      : undefined;
  };
  const pad = async (action, ev = event()) => {
    field.pad()[action](ev);
    await render();
    assert.ok(ev.stopped);
  };
  return { ...app, box, pad, edit, drafts: plugin.content.props.controller.drafts };
}

test("a menu of the panel opens in place, without the one of Steam", async (t) => {
  const { field, view, render, plugin } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  const list = () => view.elements.filter((n) => n.props.role === "option");
  const button = () => {
    const from = view.elements.findIndex((n) => n.props.label === "Translate to");
    return view.elements.slice(from).find((n) => n.props["aria-haspopup"]).props;
  };
  const pick = async (label) => {
    list()
      .find((n) => n.props.children === label)
      .props.onClick();
    await render();
  };
  assert.deepEqual(list(), []);
  button().onClick();
  await render();
  assert.equal(list().length, 11);
  assert.equal(list().filter((n) => n.props["aria-selected"]).length, 1);
  const back = event();
  view.elements.find((n) => n.props.role === "listbox").props.onCancelButton(back);
  await render();
  assert.ok(back.stopped, "B closes the list and not the plugin");
  assert.deepEqual(list(), []);
  button().onClick();
  await render();
  await pick("Italian");
  assert.equal(view.profiles, undefined, "the same choice changes nothing");
  button().onClick();
  await render();
  await pick("French");
  assert.deepEqual(list(), []);
  assert.equal(field("Translate to").selectedOption, "fr");
});

test("every change is saved at once, and a closed panel does not read them again", async (t) => {
  const { field, view, render, plugin } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  const read = () => view.calls.filter((name) => name === "profile").length;
  const before = read();
  view.visible = false;
  await render();
  view.visible = true;
  await render();
  assert.equal(read(), before);
  await field.open("Look");
  field("Font").onChange({ data: "serif" });
  await render();
  const [id, saved] = view.profiles.at(-1);
  assert.equal(id, 123);
  assert.equal(saved.options.baseStyle.font, "serif");
  await field.panel();
  await field.open("Look");
  assert.equal(field("Font").selectedOption, "serif");
  const alert = () => view.elements.some((n) => n.props.role === "alert");
  view.rejectProfile = true;
  field("Font").onChange({ data: "mono" });
  await render();
  assert.ok(alert());
  assert.equal(field("Font").selectedOption, "mono");
  view.rejectProfile = false;
  field("Font").onChange({ data: "sans" });
  await render();
  assert.ok(!alert());
  // Two changes in a row: the failure of the first one arrives when the second is on the disk.
  const answers = [Promise.withResolvers(), Promise.withResolvers()];
  view.answers = [...answers];
  for (const data of ["serif", "mono"]) {
    field("Font").onChange({ data });
    await render();
  }
  answers[1].resolve(true);
  answers[0].resolve(false);
  view.answers = undefined;
  await render();
  assert.ok(!alert());
  await field.open("Words");
  field("Glossary profile").onChange({ data: 0 });
  await render();
  const count = view.profiles.length;
  await field.open("Reading");
  field("Wait 5 seconds").onChange(false);
  await render();
  assert.equal(view.profiles.length, count, "no profile leaves nothing on the disk");
});

test("one picture, no idle overlay, D-pad and repeat, confirm after panel unmount", async (t) => {
  const { view, edit, render, pad, box, drafts, field } = await editing(t, {
    picture: "data:image/png;base64,AA==",
  });
  await edit();
  assert.equal(view.pictureGame, 123);
  assert.equal(view.picker.find((n) => n.type === "img").props.src, view.picture);
  assert.deepEqual(view.calls, ["picture"]);
  assert.deepEqual(view.layers, []);
  assert.deepEqual(box(), [10, 20, 80, 60]);
  view.mounted = false;
  await render();
  const right = event(12);
  await pad("onGamepadDirection", right);
  assert.ok(right.prevented);
  await pad("onSecondaryButton");
  await pad("onGamepadDirection", event(9, true));
  assert.deepEqual(box(), [11, 20, 80, 57]);
  await pad("onOKButton");
  assert.equal(box(), undefined);
  assert.deepEqual(drafts.get(123).area, [0.11, 0.2, 0.8, 0.57]);
  assert.equal(drafts.get(123).band, "custom");
  view.mounted = true;
  await render();
  await field.open("Reading");
  assert.match(field("Choose area").description, /80% × 57%/);
  await edit();
  await pad("onOptionsButton");
  assert.deepEqual(box(), [0, 0, 100, 100]);
  await pad("onOKButton");
  assert.equal(drafts.get(123).band, "whole");
  assert.equal(drafts.get(123).area, undefined);
});

test("closing the game while waiting for the menu prevents capture", async (t) => {
  const { field, render, switchGame, view } = await editing(t);
  await field.open("Reading");
  DFL.Router.WindowStore.GamepadUIMainWindowInstance.MenuStore.IsAnySideMenuVisible = () => true;
  field("Choose area").onClick();
  await switchGame(null);
  t.mock.timers.tick(100);
  await render();
  t.mock.timers.tick(250);
  await render();
  assert.ok(!view.calls.includes("picture"));
  assert.notEqual(view.path, AREA);
});

test("empty picture uses a grid, touch draws, moves and resizes down to 5%", async (t) => {
  const { view, edit, render, box, pad, drafts } = await editing(t);
  await edit();
  assert.ok(!view.picker.some((n) => n.type === "img"));
  const drag = async (kind, x, y, a, b) => {
    const surface = view.picker.find((n) => n.props.onPointerDown && n.props.onPointerMove).props;
    assert.match(surface.style.backgroundImage, /gradient/);
    assert.equal(surface.style.touchAction, "none");
    let captured;
    const e = {
      pointerId: 8,
      button: 0,
      target: { dataset: { kind } },
      currentTarget: {
        getBoundingClientRect: () => ({ left: 20, top: 40, width: 800, height: 500 }),
        setPointerCapture: (id) => {
          captured = id;
        },
      },
    };
    surface.onPointerDown({ ...e, clientX: 20 + x * 8, clientY: 40 + y * 5 });
    assert.equal(captured, 8);
    surface.onPointerMove({ ...e, clientX: 20 + a * 8, clientY: 40 + b * 5 });
    surface.onLostPointerCapture(e);
    await render();
  };
  await drag(undefined, 95, 95, 35, 20);
  assert.deepEqual(box(), [35, 20, 60, 75]);
  await drag("move", 50, 50, 0, 0);
  assert.deepEqual(box(), [0, 0, 60, 75]);
  await drag("se", 60, 75, 1, 1);
  assert.deepEqual(box(), [0, 0, 5, 5]);
  await drag("move", 2, 2, 110, 110);
  assert.deepEqual(box(), [95, 95, 5, 5]);
  await pad("onCancelButton");
  assert.equal(drafts.size, 0);
  assert.equal(box(), undefined);
});

test("changing language keeps the selection and only confirmed areas survive a game change", async (t) => {
  const { edit, field, box, pad, render, switchGame, drafts } = await editing(t);
  await edit();
  await pad("onGamepadDirection", event(9));
  await field.panel();
  field("Translate to").onChange({ data: "fr" });
  await render();
  assert.equal(field("Translate to").selectedOption, "fr");
  assert.deepEqual(box(), [10, 19, 80, 60]);
  await pad("onOKButton");
  assert.equal(drafts.get(123).target, "fr");
  await edit();
  await pad("onOptionsButton");
  await switchGame(456);
  assert.equal(box(), undefined);
  await field.open("Reading");
  assert.equal(field("Choose area").description, "Entire screen");
  await edit();
  assert.deepEqual(box(), [10, 20, 80, 60]);
  await switchGame(123);
  await edit();
  assert.deepEqual(box(), [10, 19, 80, 60]);
  await switchGame(null);
  assert.equal(box(), undefined);
  assert.equal(drafts.has(456), false);
});
test("focus change cancels before the panel poll, and leaving the route discards the picture", async (t) => {
  const { view, edit, box, render, switchGame, drafts } = await editing(t);
  await edit();
  DFL.Router.MainRunningApp = { appid: 456 };
  view.focusEvent({ focusedApp: DFL.Router.MainRunningApp });
  await render();
  assert.equal(box(), undefined);
  await switchGame(123);
  await edit();
  DFL.Navigation.NavigateBack();
  await render();
  assert.equal(drafts.size, 0);
  await edit();
  assert.deepEqual(box(), [10, 20, 80, 60]);
});
test("a profile failure cancels the selection but a catalog outage does not", async (t) => {
  const { view, edit, field, box, render } = await editing(t, { busy: true });
  await edit();
  view.fail = "catalog";
  await field.panel();
  t.mock.timers.tick(500);
  await render();
  assert.ok(view.calls.includes("catalog"));
  assert.deepEqual(box(), [10, 20, 80, 60]);
  view.fail = "profile";
  field("Translate to").onChange({ data: "fr" });
  await render();
  assert.equal(box(), undefined);
  assert.ok(field("Reload saved profile"));
});

test("recorded shortcuts show button names and On input ignores motion", async (t) => {
  const { plugin, field, view, render } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  field("On input").onClick();
  await render();
  await field.open("Reading");
  assert.equal(field("Enhanced OCR").checked, false);
  field("Enhanced OCR").onChange(true);
  await render();
  await field.open("Keys");
  field("Hide/show").onChange({ data: "record" });
  await render();
  assert.equal(field("Hide/show").rgOptions, undefined);
  assert.equal(field("Open/stop").disabled, true);
  const pressed = event(2);
  view.elements.find((n) => n.props.onButtonDown).props.onButtonDown(pressed);
  assert.ok(pressed.stopped && pressed.prevented, "B is recorded and does not close the panel");
  field("Cancel").onClick();
  await render();
  assert.equal(view.buttonEvent, undefined);
  field("Hide/show").onChange({ data: "record" });
  await render();
  t.mock.timers.enable({ apis: ["setTimeout"] });
  view.buttonEvent(0, 4, true);
  view.buttonEvent(0, 2, true);
  view.buttonEvent(0, 4, false);
  t.mock.timers.tick(300);
  t.mock.timers.reset();
  await render();
  assert.ok(field("Hide/show").rgOptions.some((v) => v.label === "D-pad up + X"));
  await field.panel();
  field("Confirm offline play").onChange(true);
  await render();
  field("Start").onClick();
  await render();
  assert.equal(view.started.onInput, true);
  assert.equal(view.started.enhancedOCR, true);
});

test("a shortcut opens Ludoglot only in the game and before a session", async (t) => {
  const { plugin, field, view, render, ticks, settings } = await ship(t);
  t.after(() => plugin.onDismount());
  const controller = plugin.content.props.controller;
  const tick = async () => {
    for (const fn of ticks) fn();
    await settle();
  };
  await render();
  view.focusEvent({ focusedApp: { appid: 123 } });
  await tick();
  assert.equal(view.listening, undefined, "nothing listens until a shortcut is chosen");
  controller.drafts.set(123, { ...settings, band: "whole", sessionShortcut: [30, 9] });
  await tick();
  assert.deepEqual(view.listening, [[30, 9], []]);
  assert.deepEqual(view.opened, []);
  view.pressed = true;
  await tick();
  assert.deepEqual(view.opened, [999]);
  assert.ok(!view.calls.includes("start"), "the shortcut never confirms by itself");
  const asked = () => view.calls.filter((name) => name === "opening").length;
  view.pressed = true;
  for (const fn of ticks) fn();
  view.focusEvent({ focusedApp: { appid: 0 } });
  await settle();
  assert.deepEqual(view.opened, [999], "the game was left before the answer");
  let before = asked();
  await tick();
  assert.equal(asked(), before, "another window has the buttons");
  view.focusEvent({ focusedApp: { appid: 123 } });
  await settle();
  await controller.start(123, true, controller.drafts.get(123));
  before = asked();
  await tick();
  assert.equal(asked(), before, "the session reads its own shortcuts");
  controller.stop();
  await render();
  await field.open("Keys");
  assert.ok(field("Open/stop"));
});

test("the shortcut of a saved profile works before the panel is opened", async (t) => {
  const { plugin, settings, view, ticks } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.sessionShortcut = "lower";
  settings.deviceKeys = { sessionShortcut: [29, 31] };
  view.fail = "profile";
  view.focusEvent({ focusedApp: { appid: 123 } });
  await settle();
  view.fail = undefined;
  for (let n = 0; n < 5; n++) for (const fn of ticks) fn();
  assert.equal(view.calls.filter((m) => m === "profile").length, 1, "no request at every tick");
  view.focusEvent({ focusedApp: { appid: 123 } });
  await settle();
  view.pressed = true;
  for (const fn of ticks) fn();
  await settle();
  assert.deepEqual(view.listening, ["lower", [29, 31]]);
  assert.deepEqual(view.opened, [999]);
});

test("a notice over the game says what happens and leaves before the screen is read", async (t) => {
  const { plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const controller = plugin.content.props.controller;
  const shown = async (stage, blocks) => {
    Object.assign(view, { stage, blocks });
    await controller.tick(123, false);
    await render();
    return view.screen.find((el) => el.props.role === "status")?.props.children;
  };
  view.focusEvent({ focusedApp: { appid: 123 } });
  await controller.start(123, true, { ...settings, band: "whole", manual: true, shortcut: [45] });
  assert.match(await shown("loading"), /Loading the model/);
  assert.deepEqual(view.layers, [1], "Steam draws over the game");
  assert.equal(await shown("ready"), "R4 · Translate");
  assert.equal(await shown(undefined), undefined);
  assert.deepEqual(view.layers, []);
  assert.equal(await shown("reading"), "Reading…");
  assert.equal(await shown("translating"), "Translating…");
  assert.equal(await shown("done", [{ text: "Ciao", box: [0, 0, 0.5, 0.1] }]), undefined);
  view.refusal = "Google is refusing requests for now. Trying again in 1 min.";
  const known = [{ text: "Ciao", box: [0, 0, 0.5, 0.1] }];
  assert.equal(await shown("refused", known), view.refusal, "why the rest of the page is missing");
  assert.ok(view.screen.some((el) => el.props.children === "Ciao"));
  assert.equal(await shown(undefined), undefined);
  assert.equal(await shown("reading"), "Reading…");
  assert.equal(await shown("ready"), undefined, "hiding a page needs no explanation");
  assert.equal(await shown("hidden"), "L5 + R5 · Show again");
  assert.equal(await shown("off"), "Translation off");
  assert.equal(await shown("ready"), "R4 · Translate");
  await controller.tick(123, true);
  await render();
  assert.ok(!view.screen.some((el) => el.props.role === "status"), "nothing under a menu");
});

test("a refusal is told once until the service answers again", async (t) => {
  const { plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const controller = plugin.content.props.controller;
  const timers = [];
  t.mock.method(globalThis, "setTimeout", (fn, ms) => timers.push([fn, ms]));
  const shown = async (stage, refusal) => {
    Object.assign(view, { stage, refusal });
    await controller.tick(123, false);
    await render();
    return view.screen.find((el) => el.props.role === "status")?.props.children;
  };
  const wait = async () => {
    for (const [fn, ms] of timers.splice(0)) if (ms === 8000) fn();
    await render();
  };
  const refusal = "Google is refusing requests for now. Trying again in 1 min.";
  view.focusEvent({ focusedApp: { appid: 123 } });
  await controller.start(123, true, { ...settings, band: "whole", manual: false });
  assert.equal(await shown("refused", refusal), refusal);
  await wait();
  for (let n = 0; n < 3; n++) {
    assert.equal(await shown("reading", refusal), "Reading…");
    assert.equal(await shown("refused", refusal), undefined, "it was already told");
  }
  await shown("done", undefined);
  assert.equal(await shown("refused", refusal), refusal, "a new refusal is news");
});

test("a short notice goes away by itself", async (t) => {
  const { plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const controller = plugin.content.props.controller;
  const timers = [];
  t.mock.method(globalThis, "setTimeout", (fn, ms) => timers.push([fn, ms]));
  view.focusEvent({ focusedApp: { appid: 123 } });
  await controller.start(123, true, { ...settings, band: "whole", manual: true });
  view.stage = "empty";
  await controller.tick(123, false);
  await render();
  const status = () => view.screen.some((el) => el.props.role === "status");
  assert.ok(status());
  for (const [fn, ms] of timers) if (ms === 2500) fn();
  await render();
  assert.ok(!status());
  assert.deepEqual(view.layers, []);
});

test("a keyboard is added to the buttons, and only the same combination is refused", async (t) => {
  const { plugin, field, view, render, ticks } = await ship(t);
  t.after(() => plugin.onDismount());
  const draft = () => plugin.content.props.controller.drafts.get(123);
  const press = async (label, chord) => {
    field(label).onChange({ data: "record" });
    await render();
    view.chord = chord;
    for (let n = 0; n < 3; n++) {
      for (const fn of ticks) fn();
      await render();
    }
  };
  await render();
  await render();
  await field.open("Keys");
  // The back buttons, as the plugin reads them from the Deck.
  await press("Hide/show", [549, 551]);
  assert.deepEqual(draft().pauseShortcut, [45, 33]);
  assert.ok(field("Hide/show").rgOptions.some((o) => o.label === "R4 + R5"));
  field("Hide/show").onChange({ data: "lower" });
  await render();
  await press("Hide/show", [29, 20]);
  assert.deepEqual(draft().deviceKeys, { pauseShortcut: [29, 20] });
  assert.equal(field("Hide/show").selectedOption, "lower");
  assert.ok(field("Hide/show").rgOptions.some((o) => o.label === "Remove Ctrl + T"));
  await press("Open/stop", [20, 29]);
  assert.deepEqual(draft().deviceKeys, { pauseShortcut: [29, 20] });
  const problem = () => view.elements.find((el) => el.props.role === "status")?.props.children;
  assert.match(problem(), /“Hide\/show” already uses these buttons/);
  assert.match(problem(), /Hide\/show will lose Ctrl \+ T\./);
  // One button of a combination, and the same button with others, are free.
  await press("Open/stop", [551]);
  assert.deepEqual(draft().sessionShortcut, [33]);
  await press("Open/stop", [548, 550]);
  assert.deepEqual(draft().sessionShortcut, [44, 32]);
  assert.equal(problem(), undefined);
  await press("Hide/show", [551]);
  await press("Open/stop", [550, 551]);
  assert.deepEqual(draft().sessionShortcut, [32, 33], "R5 alone does not block L5 + R5");
  const labels = field("Open/stop").rgOptions.map((o) => o.label);
  assert.deepEqual(labels, ["Record buttons…", "L5 + R5", "L4 + R4", "Off"]);
  field("Hide/show").onChange({ data: "remove" });
  await render();
  assert.deepEqual(draft().deviceKeys, {});
});

test("a preset that Hide/show would move to cannot be the one of another action", async (t) => {
  const { plugin, field, view, render } = await ship(t);
  t.after(() => plugin.onDismount());
  const draft = () => plugin.content.props.controller.drafts.get(123);
  await render();
  field("Manual").onClick();
  await render();
  await field.open("Keys");
  const set = async (label, data) => {
    field(label).onChange({ data });
    await render();
  };
  await set("Translate", [45]);
  await set("Open/stop", "upper");
  assert.equal(draft().sessionShortcut, "upper");
  // Hide/show has L5 + R5 only until Translate takes it. Then it would have L4 + R4.
  await set("Translate", "lower");
  assert.deepEqual(draft().shortcut, [45], "Start would refuse it");
  const problem = view.elements.find((el) => el.props.role === "status")?.props.children;
  assert.match(problem, /“Hide\/show” already uses these buttons/);
  assert.match(problem, /Hide\/show will be turned off\./);
});

test("Google Translate needs no model list and cannot follow the story", async (t) => {
  const { field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  await field.choose("Translation", "Google Translate · Cloud API");
  assert.equal(field("Cloud Translation API key").type, "password");
  assert.equal(field("Character limit per session").selectedOption, 10000);
  field("Character limit per session").onChange({ data: 1000 });
  await render();
  assert.equal(field("Character limit per session").selectedOption, 1000);
  assert.equal(field("One model for everything"), undefined);
  assert.equal(field("Model ID"), undefined);
  field("Cloud Translation API key").onChange({ target: { value: "fake" } });
  await render();
  await field.panel();
  assert.equal(field("Start").description, "Allow text sharing.");
  await field.open("Model");
  await field.list("Context");
  assert.ok(!field.choices().some(({ name }) => /Google Translate/.test(name)));
});

test("free Google is opt-in and explains the unofficial service before starting", async (t) => {
  const { catalog, field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  catalog.models["hy-mt3"].installed = false;
  await render();
  await field.open("Model");
  assert.match(field.current("Translation"), /Hy-MT3 1\.8B/, "nothing goes online by itself");
  await field.choose("Translation", "Google Translate (free, unofficial)");
  for (const label of [
    "API key",
    "Cloud Translation API key",
    "API endpoint",
    "Character limit per session",
    "Model ID",
    "One model for everything",
  ])
    assert.equal(field(label), undefined, label);
  await field.panel();
  const consent = field("Allow text sharing for this session");
  assert.equal(consent.checked, false);
  assert.match(consent.description, /text.*Google|Google.*text/i);
  assert.match(consent.description, /unofficial/i);
  assert.match(consent.description, /may stop at any time/i);
  assert.equal(field("Start").disabled, true);
  consent.onChange(true);
  field("Confirm offline play").onChange(true);
  await render();
  assert.equal(field("Start").disabled, false);
  field("Start").onClick();
  await render();
  assert.equal(view.started.ai.translation.provider, "google-free");
  assert.equal(view.started.ai.translation.model, "nmt");
  assert.equal(view.started.ai.googleLimit, undefined);
});

test("a saved key returns for every role and changes only when the user edits it", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const server = { token: "", base: "http://192.168.1.20:11434/v1" };
  view.accounts = { openai: { token: "fake-one", base: "" }, compatible: server };
  await render();
  await field.open("Model");
  await field.choose("Translation", "OpenAI");
  assert.equal(field("API key").value, "fake-one");
  await field.choose("Context", "OpenAI-compatible");
  assert.equal(field("API endpoint").value, server.base);
  await field.choose("Context", "Google Gemini");
  t.mock.timers.tick(5000);
  await render();
  assert.equal(view.savedAccounts, undefined);

  view.rejectAccounts = true;
  for (const value of ["fake-t", "fake-two"]) {
    field("API key").onChange({ target: { value } });
    await render();
  }
  t.mock.timers.tick(800);
  await render();
  assert.deepEqual(view.savedAccounts, [["openai", "fake-two", ""]]);
  const written = view.profiles.map(([, settings]) => JSON.stringify(settings));
  assert.equal(new Set(written).size, written.length, "a key is not in the profile");
  assert.match(field("API key").description, /Could not save/);
  view.rejectAccounts = false;
  field("API key").onChange({ target: { value: "" } });
  await render();
  t.mock.timers.tick(800);
  await render();
  assert.deepEqual(view.savedAccounts.at(-1), ["openai", "", ""]);
  assert.match(field("API key").description, /Saved on this Deck/);
});

test("the first letter of a key does not save the profile again", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const role = { provider: "openai", model: "gpt-6-luna", effort: "" };
  view.options = { translation: role, analysis: role };
  await render();
  assert.deepEqual(view.asked, [123, "", null, ""], "the glossary is the saved one");
  await field.open("Model");
  for (const { props } of view.elements.filter((e) => e.props.label === "API key")) {
    props.onChange({ target: { value: "fake" } });
    await render();
  }
  assert.equal(field("API key").value, "fake");
  assert.equal(view.profiles, undefined);
});

test("a model that can skip its reasoning starts without it", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const role = { provider: "openai", model: "", effort: "" };
  view.options = { translation: role, analysis: { provider: "off", model: "" } };
  await render();
  await field.open("Model");
  for (const [id, effort] of [
    ["gpt-6-luna", "none"],
    ["gpt-6.2-sol", ""],
  ]) {
    field("Model ID").onChange({ target: { value: id } });
    await render();
    assert.equal(view.profiles.at(-1)[1].options.translation.effort, effort, id);
  }
});

test("the translations of a game are kept or cleared from the panel", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await render();
  await field.open("Words");
  assert.equal(field("Keep on this Deck").selectedOption, 0);
  assert.equal(field("Clear cache"), undefined);
  field("Keep on this Deck").onChange({ data: 5000 });
  await render();
  await render();
  assert.equal(field("Keep on this Deck").selectedOption, 5000);
  field("Clear cache").onClick();
  await render();
  assert.equal(view.cacheCalls.length, 2);
  field("Confirm: clear every language").onClick();
  await render();
  await render();
  assert.deepEqual(view.cacheCalls.at(-1), [123, 5000, true]);
  assert.equal(field("Clear cache"), undefined);
  field("Glossary profile").onChange({ data: 0 });
  await render();
  await render();
  assert.equal(field("Keep on this Deck"), undefined);
});

test("a missing part of Steam blocks Start but keeps the settings", async (t) => {
  const { field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  DFL.Router.WindowStore.GamepadUIMainWindowInstance.CompositionStateStore = undefined;
  await render();
  assert.equal(field("Start").description, "Steam overlay unavailable");
  assert.equal(field("Confirm offline play").disabled, true);
  assert.equal(field("Translate to").selectedOption, "it");
});

test("a session pauses while the console sleeps and goes on when it wakes up", async (t) => {
  const { plugin, pulses, render, settings, ticks, view } = await ship(t);
  t.after(() => {
    globalThis.window.SuspendResumeStore = undefined;
    plugin.onDismount();
  });
  await render();
  const ctl = plugin.content.props.controller;
  await ctl.start(123, true, { ...settings, band: "whole" });
  view.focusEvent({ focusedApp: { appid: 123 } });
  const tick = async (times = 1) => {
    for (let n = 0; n < times; n++) {
      for (const run of ticks) run();
      await settle();
    }
  };
  await tick();
  const count = (name) => view.calls.filter((method) => method === name).length;
  const beats = pulses.length;
  window.SuspendResumeStore = { suspending: true };
  await tick(5);
  assert.deepEqual([count("sleep"), pulses.length], [1, beats]);
  assert.match(ctl.snapshot().message, /sleeps/);
  assert.equal(ctl.snapshot().active, true);

  // Decky may answer late right after the wake-up.
  window.SuspendResumeStore = { suspending: false };
  view.fail = "heartbeat";
  await tick();
  assert.equal(ctl.snapshot().active, true);
  view.fail = undefined;
  await tick();
  assert.equal(pulses.length, beats + 1);
  assert.equal(ctl.snapshot().message, "");
  assert.equal(count("stop"), 0);

  // Without a real sleep, the translation does not stay paused for ever.
  const now = performance.now();
  window.SuspendResumeStore = { suspending: true };
  await tick();
  t.mock.method(performance, "now", () => now + 61_000);
  await tick();
  assert.equal(pulses.length, beats + 2);
});

const INTERRUPTED = "Download interrupted. Check the network, permissions and disk space.";
function newInstall(catalog) {
  Object.assign(catalog.models["hy-mt3"], { installed: false, needed: 1_386_000_000 });
  Object.assign(catalog.ocr, { installed: false, needed: 17_000_000 });
  catalog.free = 40_000_000_000;
}

test("a new player gets to the first translation in three presses, without leaving the panel", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  await render();
  const paths = new Set();
  const main = (label) => {
    const button = field.button(label);
    assert.ok(button, `${label} is not in the panel`);
    assert.equal(view.path, undefined, "no page is needed");
    paths.add(button.path);
    return button.props;
  };
  const poll = async () => {
    t.mock.timers.tick(500);
    await render();
  };
  await field.panel();
  assert.match(main(/^Download Hy-MT3 1\.8B$/).description, /1\.4 GB/);
  main(/^Download/).onClick(); // 1
  await render();
  assert.deepEqual(view.installs, ["hy-mt3"]);
  main(/^Cancel · 0%$/);
  catalog.progress = 0.4;
  await poll();
  main(/^Cancel · 40%$/);
  Object.assign(catalog, { busy: "", progress: 1, message: "Installation complete" });
  catalog.models["hy-mt3"].installed = catalog.ocr.installed = true;
  await poll();
  assert.equal(main(/^Start$/).disabled, true);
  field("Confirm offline play").onChange(true); // 2
  await render();
  assert.equal(main(/^Start$/).disabled, false);
  main(/^Start$/).onClick(); // 3
  await render();
  assert.equal(view.started.model, "hy-mt3");
  assert.ok(field("Stop"));
  paths.add(field.button(/^Stop$/).path);
  assert.equal(paths.size, 1, "the focus stays on the same button while its meaning changes");
});

test("without a game the panel downloads the model, and shows it also after the panel was closed", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  await render();
  await field.panel();
  await switchGame(null);
  const download = field.button(/^Download Hy-MT3 1\.8B$/);
  assert.ok(download, "a game is not needed to download");
  download.props.onClick();
  await render();
  assert.deepEqual(view.installs, ["hy-mt3"]);
  view.visible = view.mounted = false;
  await render();
  catalog.progress = 0.7;
  view.visible = view.mounted = true;
  await render();
  field.button(/^Cancel · 70%$/).props.onClick();
  await render();
  assert.ok(view.calls.includes("cancel_install"));
  assert.equal(field.button(/^Cancel/), undefined);
});

test("two quick presses before the catalog replies start one download and never cancel it", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, delayed, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  await render();
  view.holdCatalog = true;
  const download = field("Download Hy-MT3 1.8B");
  download.onClick();
  download.onClick();
  await render();
  assert.equal(field("Download Hy-MT3 1.8B").disabled, true);
  delayed.resolve();
  await render();
  assert.deepEqual(view.installs, ["hy-mt3"]);
  assert.ok(!view.calls.includes("cancel_install"));
  assert.equal(field("Cancel · 0%").disabled, false);
});

test("a running download clears a lost install reply but keeps a failed cancel", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  await render();
  view.loseReply = true;
  field("Download Hy-MT3 1.8B").onClick();
  await render();
  assert.equal(field("Cancel · 0%").description, "Verifying and installing…");
  view.fail = "cancel_install";
  field("Cancel · 0%").onClick();
  await render();
  t.mock.timers.tick(500);
  await render();
  assert.equal(field("Cancel · 0%").description, "Check the connection to Decky.");
});

test("work that ends before the first look at the catalog explains itself after a lost reply", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  Object.assign(catalog, { message: INTERRUPTED, messageModel: "hy-mt3" });
  await render();
  const again = async () => {
    field("Try again · Hy-MT3 1.8B").onClick();
    await render();
    return field("Try again · Hy-MT3 1.8B").description;
  };
  view.fail = "install";
  assert.match(await again(), /Check the connection to Decky/, "the old message explains nothing");
  view.fail = undefined;
  Object.assign(view, { loseReply: true, ended: "Verification failed. Download it again." });
  const reason = await again();
  assert.match(reason, /Verification failed/);
  assert.doesNotMatch(reason, /Check the connection to Decky/);
});

test("an interrupted Qwen download does not blame Hy-MT3 in the panel", async (t) => {
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  Object.assign(catalog, { message: INTERRUPTED, messageModel: "qwen3" });
  await render();
  assert.ok(field("Download Hy-MT3 1.8B"));
  await field.open("Model");
  field("Other downloads").onClick();
  await render();
  field("Download model").onChange({ data: "qwen3" });
  await render();
  assert.doesNotMatch(field("Download and install").description, /interrupted/);
  assert.ok(view.elements.some((el) => el.props.description === INTERRUPTED));
});

test("“Settings” receives the focus when the main button goes away", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  await render();
  await switchGame(null);
  field("Download Hy-MT3 1.8B").onClick();
  await render();
  field.focus(/^Cancel/);
  catalog.models["hy-mt3"].installed = catalog.ocr.installed = true;
  Object.assign(catalog, { busy: "", message: "Installation complete" });
  t.mock.timers.tick(500);
  await render();
  assert.equal(field.button(/^Cancel/), undefined);
  assert.equal(view.focused, "Settings");
});

test("a download that failed shows why in the panel and starts again from there", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  newInstall(catalog);
  Object.assign(catalog, { message: INTERRUPTED, messageModel: "hy-mt3" });
  await render();
  await field.panel();
  const retry = field.button(/try again/i);
  assert.ok(retry?.props.description.includes(INTERRUPTED));
  retry.props.onClick();
  await render();
  assert.deepEqual(view.installs, ["hy-mt3"]);
  // The last message of the catalog is not always a failure.
  Object.assign(catalog, { busy: "", message: "Model removed" });
  t.mock.timers.tick(500);
  await render();
  assert.ok(field.button(/^Download Hy-MT3 1\.8B$/));
});

test("offline play is confirmed once for each game, text sharing every time", async (t) => {
  const { field, plugin, render, settings, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const sharing = "Allow text sharing for this session";
  const confirmed = () => field("Confirm offline play").checked;
  const reopen = async () => {
    view.visible = false;
    await render();
    view.visible = true;
    await render();
  };
  view.accounts = { gemini: { token: "synthetic", base: "" } };
  view.options = { translation: { provider: "gemini", model: "test", effort: "" } };
  await render();
  await field.panel();
  assert.equal(confirmed(), false, "an old profile has no confirmation");
  field("Confirm offline play").onChange(true);
  await render();
  const [id, saved] = view.profiles.at(-1);
  assert.deepEqual([id, saved.offline], [123, true]);
  field(sharing).onChange(true);
  await render();
  assert.equal(field("Start").disabled, false);
  await reopen();
  assert.deepEqual([confirmed(), field(sharing).checked], [true, false]);
  field("Translate to").onChange({ data: "fr" });
  await render();
  assert.equal(confirmed(), true, "a setting does not reset it");
  await switchGame(456);
  assert.equal(confirmed(), false, "another game asks again");
  await switchGame(123);
  assert.equal(confirmed(), true);

  // Steam starts again: only what is on the disk is left.
  plugin.content.props.controller.drafts.clear();
  settings.offline = true;
  await switchGame(null);
  await switchGame(123);
  assert.equal(confirmed(), true);
  field(sharing).onChange(true);
  await render();
  assert.equal(field("Start").disabled, false);
  field("Confirm offline play").onChange(false);
  await render();
  assert.equal(confirmed(), false);
  assert.equal(field("Start").disabled, true);
  assert.notEqual(view.profiles.at(-1)[1].offline, true);
});

test("a confirmation that cannot be saved still starts this session", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  view.rejectProfile = true;
  await render();
  await field.panel();
  field("Confirm offline play").onChange(true);
  await render();
  assert.ok(view.elements.some((n) => n.props.role === "alert"));
  field("Start").onClick();
  await render();
  assert.equal(view.started?.offline, true);
  assert.equal(view.started.unsaved, true);
});

test("the panel names the buttons to press, as they are now in Keys", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  await render();
  await field.panel();
  assert.match(words(view), /L4 \+ R4 · Translate/);
  assert.match(words(view), /L5 \+ R5 · Hide\/show/);
  await field.open("Keys");
  field("Translate").onChange({ data: [45] });
  await render();
  field("Hide/show").onChange({ data: "panel" });
  await render();
  await field.panel();
  assert.match(words(view), /(?<!\+ )R4 · Translate/);
  assert.doesNotMatch(words(view), /· Hide\/show/, "no buttons, nothing to press");
  field("Automatic").onClick();
  await render();
  assert.doesNotMatch(words(view), /· Translate\b/, "only Manual reads on a button");
});

test("the language of the game is chosen beside the other one, with what Steam knows", async (t) => {
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  assert.equal(field("Translate from").rgOptions.length, 5);
  assert.equal(field("Translate from").description, undefined);
  view.steamLanguage("polish");
  await render();
  assert.equal(field("Translate from").description, "In Steam this game is in Polish.");

  // Polish needs its own small file, and the rules are the ones of Polish.
  const model = catalog.models["hy-mt3"];
  Object.assign(model, { installed: false, lacks: "reader", needed: 3_000_000 });
  Object.assign(catalog, { free: 9e9 });
  await field.choose("Translate from", "Polish");
  await render();
  assert.equal(field("Translate from").description, undefined);
  assert.equal(view.profiles.at(-1)[1].source, "pl");
  assert.deepEqual(view.asked, [123, "it", null, "pl"]);
  await field("Download Polish").onClick();
  await render();
  assert.deepEqual(view.installed, ["hy-mt3", "pl"]);
  Object.assign(model, { installed: true, lacks: undefined });
  Object.assign(catalog, { busy: "", message: "Installation complete" });
  await render();

  await field.choose("Translate from", "Italian");
  assert.equal(view.profiles.at(-1)[1].source, "it");
  assert.equal(view.profiles.at(-1)[1].target, "pl", "the two languages changed places");
});

test("a hidden panel does not change the language that the settings read", async (t) => {
  const { delayed, field, plugin, render, settings, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  view.slow = true;
  await render();
  view.visible = false;
  await field.open("Reading");
  await switchGame(456);
  assert.ok(field("Pace"));
  // The answer for the game before arrives now.
  settings.source = "pl";
  delayed.resolve();
  await render();
  await render();
  assert.equal(view.catalogFor, "en");
  assert.ok(field("Pace"), "the page is not loading again");
});

test("choices without effect and technical ones stay out of the way", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.panel();
  await field.open("Reading");
  const note = field("Wait 5 seconds").description ?? "";
  assert.ok(note.length > 0 && note.length <= 90, `one short line, not "${note}"`);
  assert.doesNotMatch(words(view), /\(ms\)|timeout/i);
  field("Advanced").onChange(true);
  await render();
  assert.ok(field("OCR · interval (ms)"));
  await field.panel();
  assert.doesNotMatch(words(view), /\(ms\)|timeout/i);
  field("Manual").onClick();
  await render();
  await field.open("Reading");
  assert.equal(field("Wait 5 seconds"), undefined);

  await field.open("Model");
  await field.choose("Translation", "Codex CLI · OpenAI");
  assert.equal(field("Reasoning effort"), undefined);
  field("Advanced").onChange(true);
  await render();
  assert.ok(field("Reasoning effort"));
});

test("reading is turned off and on during a session", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await plugin.content.props.controller.start(123, true, { ...settings, band: "whole" });
  await render();
  assert.ok(field("Turn reading off"));
  field("Turn reading off").onClick();
  await render();
  assert.ok(view.calls.includes("suspend"));
  assert.ok(field("Turn reading on"));
  assert.equal(field("Turn reading off"), undefined);
});

test("buttons of another action move only when the player says so", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  const draft = () => plugin.content.props.controller.drafts.get(123);
  const set = async (label, data) => {
    field(label).onChange({ data });
    await render();
  };
  const answer = async (label) => {
    assert.ok(field(label), `“${label}” is not offered`);
    field(label).onClick();
    await render();
    assert.equal(field("Use them here"), undefined, "the question is answered");
  };
  await render();
  await field.open("Keys");
  await set("Open/stop", "upper");
  assert.ok(field("Use them here"));
  assert.equal(view.profiles, undefined, "nothing changes before the choice");
  await answer("Keep things as they are");
  assert.equal(view.profiles, undefined);
  assert.equal(field("Open/stop").selectedOption, "panel");

  await set("Open/stop", "upper");
  await answer("Use them here");
  assert.equal(field("Open/stop").selectedOption, "upper");
  assert.equal(field("Translate").selectedOption, "panel");
  const off = field("Translate").rgOptions.find((o) => o.data === "panel");
  assert.equal(off.label, "Off");

  // Hide/show never chose its buttons. It would leave L5 + R5 for L4 + R4, which Open/stop has.
  await set("Translate", "lower");
  await answer("Use them here");
  const { shortcut, pauseShortcut, sessionShortcut } = draft();
  assert.deepEqual([shortcut, pauseShortcut, sessionShortcut], ["lower", "panel", "upper"]);
});

test("moving pad buttons keeps the other action available on its keyboard", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.deviceKeys = { pauseShortcut: [29, 20] };
  await render();
  await field.open("Keys");
  field("Open/stop").onChange({ data: "lower" });
  await render();
  assert.match(words(view), /Hide\/show will lose L5 \+ R5\./);
  field("Use them here").onClick();
  await field.panel();
  assert.match(words(view), /Ctrl \+ T · Hide\/show/);
});

test("the keys of a keyboard move to the new action and the buttons stay", async (t) => {
  const { field, plugin, render, settings, ticks, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.deviceKeys = { pauseShortcut: [29, 20] };
  await render();
  await field.open("Keys");
  field("Open/stop").onChange({ data: "record" });
  await render();
  view.chord = [20, 29];
  for (let n = 0; n < 3; n++) {
    for (const fn of ticks) fn();
    await render();
  }
  assert.equal(view.profiles, undefined, "nothing changes before the choice");
  assert.ok(field("Use them here"));
  field("Use them here").onClick();
  await render();
  const draft = plugin.content.props.controller.drafts.get(123);
  assert.deepEqual(draft.deviceKeys, { sessionShortcut: [20, 29] });
  assert.equal(field("Hide/show").selectedOption, "lower");
});

const openLook = async (app) => {
  await app.render();
  await app.field.open("Look");
};
const plain = (value) => JSON.parse(JSON.stringify(value));
/** The menu of the text size, read and used through its labels as a player does. */
const textSize = ({ field, render, view }) => {
  const menu = () => field("Text size");
  return {
    labels: () => menu().rgOptions.map((o) => o.label),
    chosen: () => menu().rgOptions.find((o) => o.data === menu().selectedOption)?.label,
    async choose(label) {
      const option = menu().rgOptions.find((o) => o.label === label);
      assert.ok(option, `no choice "${label}"`);
      menu().onChange(option);
      await render();
      return plain(view.profiles.at(-1)[1].options.baseStyle ?? {});
    },
  };
};
const TEXT_SIZES = ["Same as the game", "125%", "150%", "175%", "200%"];

test("the text size is a share of the one of the game, saved only when it is larger", async (t) => {
  const app = await ship(t);
  t.after(() => app.plugin.onDismount());
  await openLook(app);
  const size = textSize(app);
  assert.deepEqual(size.labels(), TEXT_SIZES);
  assert.equal(size.chosen(), "Same as the game");
  assert.deepEqual(await size.choose("150%"), { scale: 150 });
  assert.equal(size.chosen(), "150%");
  assert.deepEqual(await size.choose("Same as the game"), {});
});

test("a fixed size of an older profile stays until the player chooses another one", async (t) => {
  const app = await ship(t);
  t.after(() => app.plugin.onDismount());
  app.settings.options = { baseStyle: { size: 24 } };
  await openLook(app);
  const size = textSize(app);
  assert.equal(size.chosen(), "Fixed · 24");
  assert.deepEqual(size.labels().toSorted(), [...TEXT_SIZES, "Fixed · 24"].toSorted());
  app.field("Font").onChange({ data: "serif" });
  await app.render();
  assert.deepEqual(plain(app.view.profiles.at(-1)[1].options.baseStyle), {
    font: "serif",
    size: 24,
  });
  assert.deepEqual(await size.choose("125%"), { font: "serif", scale: 125 });
  assert.deepEqual(size.labels(), TEXT_SIZES);
});

test("the preview draws a scene as the overlay does and follows every choice at once", async (t) => {
  const app = await ship(t);
  const { field, plugin, render, view } = app;
  t.mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => plugin.onDismount());
  view.layout = layout(window);
  await openLook(app);
  const preview = () => {
    const root = view.elements.find((n) => n.props["aria-label"] === "Preview");
    assert.ok(root, "no preview beside the settings");
    return view.elements.filter((n) => n.path?.startsWith(`${root.path}/`));
  };
  const texts = () => view.layout.texts(preview().filter((n) => /\/Page\/.*Label\//.test(n.path)));
  const sizes = () => [...texts().values()].map((node) => node.size);
  const styles = () => view.layout.styles(preview());
  assert.ok(texts().size >= 4, "a dialogue and three menu entries");
  assert.ok(!preview().some((n) => n.type === "img"));
  assert.doesNotMatch(styles(), /url\(/, "the background is drawn, not a picture");

  const before = sizes();
  await textSize(app).choose("200%");
  assert.ok(sizes().every((size, i) => size >= before[i]));
  assert.ok(
    sizes().some((size, i) => size > before[i]),
    "larger text",
  );
  for (const [label, data, drawn] of [
    ["Font", "mono", /monospace/],
    ["Text color", "#ffca54", /#ffca54/],
    ["Background", "#142237", /#142237/],
    ["Background opacity", 40, /#14223766/],
  ]) {
    assert.doesNotMatch(styles(), drawn);
    // A slider gives its number, a menu the choice.
    field(label).onChange(label === "Background opacity" ? data : { data });
    await render();
    assert.match(styles(), drawn, label);
  }
  assert.equal(view.layout.texts(view.screen).size, 0, "nothing of it over the game");
  assert.deepEqual(view.layers, []);
});

/** Show pages over the game and measure their labels. */
async function measured(t) {
  const { plugin, render, settings, view } = await ship(t);
  t.mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => plugin.onDismount());
  view.layout = layout(window);
  const { controller } = plugin.content.props;
  view.focusEvent({ focusedApp: { appid: 123 } });
  await controller.start(123, true, { ...settings, band: "whole", manual: true });
  const draw = async () => {
    await render();
    return view.layout.texts(view.screen);
  };
  return {
    draw,
    fonts: view.layout.fonts,
    /** The backend puts the choices of the player in the style of every block and panel. */
    async show({ blocks, panels = [] }, style = {}) {
      const styled = (items) => items.map((v) => ({ ...v, style: { ...v.style, ...style } }));
      Object.assign(view, { stage: "done", blocks: styled(blocks), panels: styled(panels) });
      await controller.tick(123, false);
      return draw();
    },
  };
}
const sizesOf = (nodes) => new Map([...nodes].map(([text, node]) => [text, node.size]));
/** Tell whether a label is inside an area of the screen, given in shares of it. */
function assertInside(node, [x, y, width, height], text) {
  const rect = node.getBoundingClientRect();
  const [across, down] = [window.innerWidth, window.innerHeight];
  const slack = 0.6; // The browser rounds to whole pixels.
  assert.ok(rect.left >= x * across - slack, `${text}: left`);
  assert.ok(rect.top >= y * down - slack, `${text}: top`);
  assert.ok(rect.left + rect.width <= (x + width) * across + slack, `${text}: right`);
  assert.ok(rect.top + rect.height <= (y + height) * down + slack, `${text}: bottom`);
}

test("larger text in panels and loose labels of one page stays in the space of each", async (t) => {
  const { show } = await measured(t);
  const column = (panel, x) => [
    { panel, text: `Capitolo ${panel}`, box: [x, 0.1, 0.2, 0.05], line: 0.05, room: 0.1 },
    { panel, text: `Apri la porta ${panel}`, box: [x, 0.2, 0.3, 0.03], line: 0.03, room: 0.2 },
  ];
  const page = {
    panels: [0.05, 0.55].map((x) => ({ box: [x, 0.1, 0.4, 0.15], room: 0.3, count: 2 })),
    blocks: [
      ...column(0, 0.05),
      ...column(1, 0.55),
      { text: "Mappa", box: [0.05, 0.6, 0.1, 0.04], line: 0.035, room: 0.1, sides: [0.05, 0.4] },
      // A number of the game follows at once, below and on the right.
      {
        text: "Pozioni",
        box: [0.55, 0.6, 0.08, 0.04],
        line: 0.035,
        room: 0.04,
        sides: [0.55, 0.64],
      },
    ],
  };
  const before = sizesOf(await show(page));
  const nodes = await show(page, { scale: 150 });
  const after = sizesOf(nodes);
  for (const text of ["Capitolo 0", "Apri la porta 0", "Capitolo 1", "Apri la porta 1", "Mappa"])
    assert.ok(Math.abs(after.get(text) - before.get(text) * 1.5) < 0.01, `${text} has the room`);
  assert.ok(after.get("Pozioni") >= before.get("Pozioni"));
  for (const [i, x] of [0.05, 0.55].entries())
    for (const text of [`Capitolo ${i}`, `Apri la porta ${i}`])
      assertInside(nodes.get(text), [x, 0.1, 0.4, 0.3], text);
  assertInside(nodes.get("Mappa"), [0.05, 0.6, 0.35, 0.1], "Mappa");
  assertInside(nodes.get("Pozioni"), [0.55, 0.6, 0.09, 0.04], "Pozioni");
});

test("at 200% the entries of a crowded inventory stay in their cells", async (t) => {
  const { show } = await measured(t);
  const names = ["Spada", "Pozione di cura", "Scudo del guardiano", "Chiave", "Mantello di lana"];
  const cells = new Map();
  const blocks = Array.from({ length: 40 }, (_, i) => {
    const cell = [0.02 + (i % 5) * 0.19, 0.05 + Math.floor(i / 5) * 0.11, 0.18, 0.05];
    const [x, y, width, height] = cell;
    const text = `${names[i % 5]} ${i}`;
    cells.set(text, cell);
    return { text, box: [x, y, 0.12, 0.035], line: 0.03, room: height, sides: [x, x + width] };
  });
  const before = sizesOf(await show({ blocks }));
  const nodes = await show({ blocks }, { scale: 200 });
  assert.equal(nodes.size, 40);
  for (const [text, node] of nodes) {
    assertInside(node, cells.get(text), text);
    assert.ok(node.size >= before.get(text), `${text} is smaller than at 100%`);
  }
  assert.ok(
    [...nodes].some(([text, node]) => node.size > before.get(text)),
    "the free part of a cell is used",
  );
});

const ONE_LABEL = {
  blocks: [
    { text: "Parla con il fabbro", box: [0.1, 0.1, 0.2, 0.04], line: 0.035, sides: [0.1, 0.3] },
  ],
};
const askedFont = (fonts, node) => {
  const face = fonts.asked[0];
  assert.ok(face, "the font was not asked for");
  assert.match(String(face.source), /data:font\/woff2;base64,d09GMg/, "it comes with the plugin");
  const [first, ...others] = node.inherited("fontFamily").split(",");
  assert.equal(first.replaceAll('"', ""), face.family.replaceAll('"', ""));
  assert.match(others.join(","), /Motiva Sans.*sans-serif/, "for the letters it does not have");
};

test("text shows before its font and fits again when the font arrives", async (t) => {
  const { draw, fonts, show } = await measured(t);
  const [node] = (await show(ONE_LABEL, { font: "legible" })).values();
  askedFont(fonts, node);
  assert.ok(node.whole, "readable with the font of the system");
  const before = node.size;
  fonts.arrive();
  await draw();
  assert.ok(node.whole, "the wider letters still fit");
  assert.ok(node.size < before);
});

test("a refused font leaves the text on screen with the font of the system", async (t) => {
  const { draw, fonts, show } = await measured(t);
  const [node] = (await show(ONE_LABEL, { font: "legible" })).values();
  askedFont(fonts, node);
  const before = node.size;
  fonts.refuse();
  const [after] = (await draw()).values();
  assert.equal(after, node);
  assert.ok(node.whole);
  assert.equal(node.size, before);
});

test("a fitted label only covers the width needed at its final size", async (t) => {
  const { show } = await measured(t);
  const { innerWidth: w, innerHeight: h } = window;
  const block = {
    text: "Riconoscimenti",
    box: [100 / w, 0.1, 136 / w, 26 / h],
    sides: [100 / w, 360 / w],
    room: 34 / h,
  };
  for (const scale of [150, 200]) {
    const [node] = (await show({ blocks: [block] }, { scale })).values();
    assert.ok(node.whole);
    assert.equal(node.clientWidth, Math.max(136, Math.ceil(node.long(block.text))));
  }
});

test("enlarged menu entries share their tightest size before taking room on the sides", async (t) => {
  const { show } = await measured(t);
  const { innerWidth: w, innerHeight: h } = window;
  for (const align of [undefined, "center", "left", "right"]) {
    const blocks = Array.from({ length: 5 }, (_, i) => {
      const width = 100 + 5 * i;
      const x = align === "left" ? 100 : align === "right" ? 300 - width : 200 - width / 2;
      return {
        text: `Opzioni ${i}`,
        box: [x / w, (34 * i) / h, width / w, 26 / h],
        sides: [0, 400 / w],
        room: (i === 4 ? 80 : 34) / h,
        style: { align },
      };
    });
    const nodes = [...(await show({ blocks }, { scale: 200 })).values()];
    assert.equal(new Set(nodes.map((n) => n.size)).size, 1, String(align));
    for (const node of nodes) {
      assert.ok(node.whole && node.size > 24);
      assert.equal(node.clientWidth, Math.ceil(node.long(node.text)));
    }
  }
});

test("the preview restores the speaker's own color after Gold and Automatic", async (t) => {
  const app = await ship(t);
  t.after(() => app.plugin.onDismount());
  app.view.layout = layout(window);
  await openLook(app);
  const color = () => app.view.layout.texts(app.view.elements).get("Mira").style.color;
  const before = color();
  for (const [label, expected] of [
    ["Gold", "#ffca54"],
    ["Automatic", before],
  ]) {
    const menu = app.field("Text color");
    menu.onChange(menu.rgOptions.find((o) => o.label === label));
    await app.render();
    assert.equal(color(), expected);
  }
});

test("preview backgrounds hug their text at the original size", async (t) => {
  const app = await ship(t);
  t.after(() => app.plugin.onDismount());
  app.view.layout = layout(window);
  await openLook(app);
  const labels = app.view.elements.filter((n) => /Preview\/.*Label\//.test(n.path));
  const nodes = app.view.layout.texts(labels);
  assert.equal(nodes.size, 5);
  for (const [text, node] of nodes) {
    assert.ok(node.whole && node.clientHeight <= node.content.height + 3, text);
  }
});
