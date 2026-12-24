import assert from "node:assert/strict";
import { test } from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import manifest from "../package.json" with { type: "json" };

let copies = 0;
// Drive the shipped panel and overlay without a Steam client. Run effects after rendering.
async function ship(t) {
  const view = { visible: true, mounted: true, calls: [], opened: [], layers: [] };
  const delayed = Promise.withResolvers();
  const ticks = new Set();
  t.mock.method(globalThis, "setInterval", (fn) => {
    ticks.add(fn);
    return fn;
  });
  t.mock.method(globalThis, "clearInterval", (fn) => ticks.delete(fn));
  const settings = {
    band: "bottom",
    position: "top",
    delay: 5,
    model: "hy-mt3",
    source: "en",
    target: "it",
  };
  const catalog = {
    busy: "",
    sources: { en: "English" },
    targets: Object.fromEntries(
      "it es fr de pt nl pl tr ja ko".split(" ").map((lang) => [lang, lang]),
    ),
    models: Object.fromEntries(
      ["hy-mt3", "qwen3", "gemma4-e2b"].map((id) => [
        id,
        {
          url: "https://huggingface.co/test/example",
          size: 1200,
          needed: 2300,
          installed: id === "hy-mt3",
        },
      ]),
    ),
    ocr: { installed: true, size: 12, needed: 0 },
    common: [],
    free: 123000,
  };
  const pulses = [];
  let Overlay;
  const api = {
    _version: 3,
    useQuickAccessVisible: () => view.visible,
    call: async (method, ...args) => {
      view.calls.push(method);
      if (view.fail === method) throw new Error("offline fixture");
      if (method === "start") {
        view.started = args[2];
        return { active: true, message: "", text: "" };
      }
      if (method === "heartbeat") {
        pulses.push(args[3]);
        return {
          active: true,
          message: args[1] ? "Close the Steam menus" : "",
          text: "",
          canSnap: !args[1],
          diag: view.diag,
        };
      }
      if (method === "accounts") return view.accounts ?? {};
      if (method === "save_account") {
        view.savedAccounts = [...(view.savedAccounts ?? []), args];
        return !view.rejectAccounts;
      }
      if (method === "cache") {
        view.cacheCalls = [...(view.cacheCalls ?? []), args];
        const [, limit, clear] = args;
        if (limit !== null) view.cache = { cacheLimit: limit, cacheCount: clear ? 0 : 12 };
        return view.cache ?? { cacheLimit: 0, cacheCount: 0 };
      }
      if (method === "input_devices") return view.devices ?? [];
      if (method === "record_shortcut") return args[0] === "poll" ? view.chord : null;
      if (["suspend", "sleep"].includes(method)) return true;
      if (method === "available") return true;
      if (method === "catalog") return view.busy ? { ...catalog, busy: "qwen3" } : catalog;
      if (method === "save_rules") {
        view.saved = args;
        if (view.rejectSave) return false;
        view.dictionary = { rules: args[2], automatic: args[3] };
        return true;
      }
      if (method === "profile") {
        if (view.dictionary) return { settings, ...view.dictionary };
        if (args[0] === 456)
          return {
            settings: { ...settings, target: "ja", delay: 0, band: "middle" },
            rules: { Sword: "剣" },
          };
        if (view.slow) await delayed.promise;
        return { settings, rules: args[1] === "fr" ? { Guild: "Guilde" } : {} };
      }
    },
    routerHook: {
      addGlobalComponent: (_name, component) => {
        Overlay = component;
      },
      removeGlobalComponent() {},
    },
  };
  globalThis.window = {
    __DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit: {
      connect: () => api,
    },
  };
  globalThis.SP_JSX = {
    jsx: (type, props, key) => ({ type, props, key }),
    jsxs: (type, props, key) => ({ type, props, key }),
  };
  globalThis.SP_REACT = { useSyncExternalStore: (_s, get) => get() };
  const listen = () => ({ unregister() {} });
  globalThis.SteamClient = {
    Input: {
      RegisterForControllerInputMessages: (cb) => {
        view.buttonEvent = cb;
        return {
          unregister() {
            view.buttonEvent = undefined;
          },
        };
      },
    },
    System: {
      UI: {
        RegisterForFocusChangeEvents: (cb) => {
          view.focusEvent = cb;
          return listen();
        },
      },
    },
  };
  globalThis.DFL = {
    Router: {
      MainRunningApp: { appid: 123, display_name: "Fixture" },
      WindowStore: {
        GamepadUIMainWindowInstance: {
          MenuStore: { IsAnySideMenuVisible: () => false },
          CompositionStateStore: {
            AddMinimumCompositionStateRequest: (level) => view.layers.push(level),
            RemoveMinimumCompositionStateRequest: (level) =>
              view.layers.splice(view.layers.indexOf(level), 1),
          },
        },
      },
    },
    Navigation: { OpenQuickAccessMenu: (tab) => view.opened.push(tab) },
    QuickAccessTab: { Decky: 999 },
  };
  const { default: init } = await import(`../dist/index.js?copy=${++copies}`);
  const plugin = init();

  const contexts = {};
  let slots, i, pending, used;
  SP_REACT.useState = (init) => {
    const idx = i++;
    if (!(idx in slots)) slots[idx] = typeof init === "function" ? init() : init;
    const here = slots;
    return [
      here[idx],
      (v) => {
        here[idx] = typeof v === "function" ? v(here[idx]) : v;
      },
    ];
  };
  SP_REACT.useEffect = (fn, deps) => {
    const idx = i++,
      here = slots;
    if (deps?.every((d, n) => here[idx]?.deps[n] === d) && here[idx]) return;
    pending.push(() => {
      here[idx]?.cleanup?.();
      here[idx] = { deps, cleanup: fn() };
    });
  };
  SP_REACT.useLayoutEffect = SP_REACT.useEffect;
  SP_REACT.useRef = (current) => SP_REACT.useState({ current })[0];
  for (const type of [
    "SliderField",
    "PanelSection",
    "PanelSectionRow",
    "DropdownItem",
    "ToggleField",
    "ButtonItem",
    "TextField",
  ])
    DFL[type] = type;
  function draw(node, out, passive = false) {
    if (!node || typeof node !== "object") return;
    if (Array.isArray(node)) {
      for (const child of node) draw(child, out, passive);
      return;
    }
    const { type, props } = node;
    if (typeof type === "function") {
      const name = (out === view.screen ? "screen " : "") + type.name + (node.key ?? "");
      used.add(name);
      slots = contexts[name] ??= [];
      i = 0;
      return draw(type(props), out, passive);
    }
    const pointer = props.style?.pointerEvents;
    const ignoresInput = pointer ? pointer === "none" : passive;
    out.push({ ...node, ignoresInput });
    draw(props.children, out, ignoresInput);
  }
  async function render() {
    for (let n = 0; n < 3; n++) {
      pending = [];
      view.elements = [];
      view.screen = [];
      used = new Set();
      if (view.mounted) draw(plugin.content, view.elements);
      draw({ type: Overlay, props: {} }, view.screen);
      for (const name of Object.keys(contexts).filter((key) => !used.has(key))) {
        for (const hook of contexts[name]) hook?.cleanup?.();
        delete contexts[name];
      }
      for (const effect of pending) effect();
      await settle();
    }
  }
  const field = (label) =>
    view.elements.find((el) => el.props.label === label || el.props.children === label)?.props;
  const switchGame = async (appid) => {
    DFL.Router.MainRunningApp = appid ? { appid, display_name: String(appid) } : undefined;
    for (const tick of ticks) tick();
    await render();
  };
  return { contexts, delayed, field, plugin, pulses, render, settings, switchGame, ticks, view };
}

test("glossary isolates rules, learned entries and proposals when confirming and deleting", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  view.dictionary = {
    rules: { Avery: "Avery", Gate: "Porta", Vale: "Valle", Wolf: "Lupo" },
    automatic: ["Gate", "Vale", "Wolf"],
  };
  plugin.content.props.controller.picks = {
    game: 123,
    target: "it",
    terms: { Vale: "Valle", Lake: "Lago" },
  };
  await render();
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
  assert.deepEqual(view.saved, [123, "it", view.dictionary.rules, ["Vale", "Wolf"]]);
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
  ]);
  await select("proposals");
  assert.deepEqual(options(), ["Lake"]);
  assert.equal(field("Delete rule"), undefined);
  field("Keep original").onChange(true);
  await render();
  field("Save as my rule").onClick();
  await render();
  assert.equal(view.saved[2].Lake, "Lake");
  assert.deepEqual(view.saved[3], ["Wolf"]);
  await select("model");
  field("Delete rule").onClick();
  await render();
  assert.deepEqual(view.saved.slice(2), [
    { Avery: "Avery", Gate: "Porta", Village: "Borgo", Lake: "Lake" },
    [],
  ]);
});

test("renaming a proposal consumes it only after a successful save", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const controller = plugin.content.props.controller;
  controller.picks = { game: 123, target: "it", terms: { Lake: "Lago", Shears: "Cesoie" } };
  await render();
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
  view.visible = false;
  await render();
  view.visible = true;
  await render();
  field("List").onChange({ data: "proposals" });
  await render();
  assert.deepEqual(
    field("Rule").rgOptions.map((o) => o.data),
    ["Shears"],
  );
});

test("a proposal entered by hand stays consumed across remount and deletion", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  plugin.content.props.controller.picks = { game: 123, target: "it", terms: { Lake: "Lago" } };
  const reopen = async () => {
    view.visible = false;
    await render();
    view.visible = true;
    await render();
  };
  await render();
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
  plugin.content.props.controller.picks = { game: 456, target: "it", terms: { Crown: "Corona" } };
  const proposed = () => field("List").rgOptions.some((o) => o.data === "proposals");
  view.dictionary = { rules: { Sword: "Spada" }, automatic: ["Sword"] };
  await render();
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
  assert.deepEqual(view.saved, [456, "it", { Key: "Chiave" }, []]);
  view.dictionary = undefined;
  field("Translate to").onChange({ data: "fr" });
  await render();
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
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  const titles = () => view.elements.map((e) => e.props.title).filter(Boolean);
  const provider = async (index, data) => {
    view.elements.filter((e) => e.props.label === "Provider")[index].props.onChange({ data });
    await render();
  };
  const set = async (label, value) => {
    field(label).onChange(value);
    await render();
  };

  assert.ok(titles().includes("Modes"));
  assert.equal(field("Remember the dialogue"), undefined);
  await set("Frequency and timeouts", true);
  assert.ok(field("OCR · interval (ms)"));
  assert.equal(field("Context · timeout (s)"), undefined);
  await set("Reading preset", { data: 0 });
  assert.equal(field("OCR · interval (ms)"), undefined);
  assert.ok(field("OCR · timeout (s)"));
  assert.ok(field("Translation · timeout (s)"));
  await provider(1, "local");
  // Hy-MT3 cannot read the notes, so the second model checks its dialogue.
  assert.match(field("Remember the dialogue").description, /checks the dialogue/);
  assert.equal(field("Remember the dialogue").checked, true);
  assert.ok(field("Context · interval (ms)"));
  await set("Local model", { data: "qwen3" });
  assert.doesNotMatch(field("Remember the dialogue").description, /checks the dialogue/);
  assert.equal(field("Accept names automatically").disabled, true);
  assert.ok(field("Context · interval (ms)"));
  await set("Remember the dialogue", false);
  assert.equal(field("Context · interval (ms)"), undefined);
  await set("Suggest names", true);
  assert.equal(field("Accept names automatically").disabled, false);
  assert.ok(field("Context · interval (ms)"));
  await provider(1, "joint");
  assert.equal(field("Context · timeout (s)"), undefined);
  assert.ok(field("Remember the dialogue"));
  await set("Translate to", { data: "fr" });
  assert.equal(field("Local model").selectedOption, "qwen3");
});

test("a single model restores the other roles and asks for the consent again", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  await render();
  field("Provider").onChange({ data: "gemini" });
  await render();
  field("One model for everything").onChange(true);
  await render();
  assert.ok(field("Remember the dialogue"));
  assert.equal(view.elements.filter((e) => e.props.label === "Provider").length, 1);
  field("Allow text sharing for this session").onChange(true);
  await render();
  field("One model for everything").onChange(false);
  await render();
  assert.equal(field("Allow text sharing for this session").checked, false);
  assert.equal(field("Remember the dialogue"), undefined);
});

test("a saved custom interval stays selectable and a preset changes the effective timings", async (t) => {
  const { field, plugin, render, settings } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.options = { timing: { ocr: [375, 11] } };
  await render();
  field("Frequency and timeouts").onChange(true);
  await render();
  assert.equal(field("Reading preset").selectedOption, -1);
  assert.ok(field("OCR · interval (ms)").rgOptions.some((v) => v.data === 375));
  assert.ok(field("OCR · timeout (s)").rgOptions.some((v) => v.data === 11));
  field("Reading preset").onChange({ data: 0 });
  await render();
  assert.equal(field("Reading preset").selectedOption, 0);
  assert.ok(field("Reading preset").rgOptions.some((v) => v.data === -1));
  field("Reading preset").onChange({ data: -1 });
  await render();
  assert.equal(field("OCR · interval (ms)").selectedOption, 375);
  assert.equal(field("OCR · timeout (s)").selectedOption, 11);
  field("Reading preset").onChange({ data: 1000 });
  await render();
  assert.equal(field("OCR · interval (ms)").selectedOption, 1000);
  assert.equal(field("Translation · interval (ms)").selectedOption, 1500);
  field("Reading preset").onChange({ data: 0 });
  await render();
  assert.equal(field("Reading preset").selectedOption, 0);
  assert.ok(field("Shortcut"));
  field("Reading preset").onChange({ data: 250 });
  await render();
  assert.equal(field("Reading preset").selectedOption, 250);
  assert.equal(field("Shortcut"), undefined);
});

test("the appearance of a game reaches the session", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  settings.options = { baseStyle: { font: "serif", size: 24 } };
  await render();
  field("Provider").onChange({ data: "codex" });
  await render();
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
  view.elements.filter((e) => e.props.label === "Provider")[1].props.onChange({ data: "codex" });
  await render();
  view.fail = "profile";
  field("Translate to").onChange({ data: "fr" });
  await render();
  view.fail = undefined;
  field("Reload saved profile").onClick();
  await render();
  assert.equal(field("Allow text sharing for this session"), undefined);
  assert.equal(
    view.elements.filter((e) => e.props.label === "Provider")[1].props.selectedOption,
    "off",
  );
});

test("the preset describes visible timings while preserving hidden custom values", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.options = { timing: { analysis: [4123, 60] } };
  await render();
  assert.equal(field("Reading preset").selectedOption, 500);
  view.elements.filter((e) => e.props.label === "Provider")[1].props.onChange({ data: "local" });
  await render();
  assert.equal(field("Reading preset").selectedOption, -1);
  field("Frequency and timeouts").onChange(true);
  await render();
  assert.equal(field("Context · interval (ms)").selectedOption, 4123);
});

test("a delayed profile cannot inherit a different game's language or settings", async (t) => {
  const { contexts, delayed, field, plugin, pulses, render, settings, switchGame, ticks, view } =
    await ship(t);
  try {
    await render();
    assert.ok(
      view.elements.some((el) => el.props.title === `Fixture · Ludoglot ${manifest.version}`),
    );
    assert.equal(field("Translate to").rgOptions.length, 10);
    assert.equal(field("Local model").rgOptions.length, 3);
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
    field("Wait 5 seconds")?.onChange(true);
    delayed.resolve();
    await render();
    assert.equal(field("Translate to").selectedOption, "fr");
    assert.equal(field("Area to read").selectedOption, "whole");
    assert.equal(field("Reading preset").selectedOption, 500);
    field("Reading preset").onChange({ data: 0 });
    await render();
    assert.equal(field("Shortcut").selectedOption, "upper");
    field("Shortcut").onChange({ data: "lower" });
    await render();
    assert.equal(field("Shortcut").selectedOption, "lower");
    assert.ok(field("Rule").rgOptions.some((r) => r.data === "Guild"));
    field("Provider").onChange({ data: "gemini" });
    await render();
    field("API key").onChange({ target: { value: "synthetic" } });
    await render();
    const consent = "Allow text sharing for this session";
    field(consent).onChange(true);
    await render();
    field("Area to read").onChange({ data: "custom" });
    await render();
    assert.equal(field(consent).checked, false);
    assert.equal(field("Confirm offline play").disabled, true);
    assert.equal(field("Area to read").selectedOption, "custom");
    view.elements.find((e) => e.props.children === "Confirm area").props.onClick();
    await render();
    assert.equal(field("Area to read").selectedOption, "custom");
    for (const [key, list] of Object.entries(contexts)) {
      for (const hook of list) hook?.cleanup?.();
      delete contexts[key];
    }
    await render();
    assert.equal(field("API key").value, "synthetic");
    assert.ok(!JSON.stringify([...plugin.content.props.controller.drafts]).includes("synthetic"));
    await switchGame(456);
    assert.equal(field("Provider").selectedOption, "local");
    field("Provider").onChange({ data: "codex" });
    await render();
    await switchGame(123);
    assert.equal(field("Provider").selectedOption, "gemini");
    // The key belongs to the service, and the consent to the game.
    assert.equal(field("API key").value, "synthetic");
    assert.equal(field(consent).checked, false);
    await switchGame(456);
    assert.equal(field("Provider").selectedOption, "codex");
    assert.equal(field(consent).checked, false);
    const ctl = plugin.content.props.controller;
    await ctl.start(456, true, { ...settings, band: "whole", manual: true, shortcut: "lower" });
    view.focusEvent({ focusedApp: { appid: 456 } });
    await settle();
    view.buttonEvent(0, 32, true);
    view.buttonEvent(0, 33, true);
    view.buttonEvent(0, 33, true);
    await settle();
    assert.deepEqual(pulses, [false, true]);
    view.buttonEvent(0, 33, false);
    view.buttonEvent(0, 32, false);
    view.buttonEvent(0, 32, true);
    view.focusEvent({ focusedApp: { appid: 0 } });
    await settle();
    view.focusEvent({ focusedApp: { appid: 456 } });
    await settle();
    view.buttonEvent(0, 33, true);
    await settle();
    assert.equal(
      pulses.filter(Boolean).length,
      1,
      "a chord cannot begin before a menu and end afterwards",
    );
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
    assert.equal(pulses.filter(Boolean).length, 1);
    view.focusEvent({ focusedApp: { appid: 456 } });
    await settle();
    await ctl.tick(456, false);
    await ctl.tick(456, false);
    assert.equal(pulses.filter(Boolean).length, 2);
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
    assert.equal(view.buttonEvent, undefined);
  } finally {
    for (const list of Object.values(contexts)) for (const hook of list) hook?.cleanup?.();
    plugin.onDismount();
    assert.equal(plugin.content.props.controller.connections, undefined);
  }
});

// Rectangles drawn over the game as [left, top, width, height], in percent of the screen.
function outlines(screen) {
  const side = (value, n) =>
    new RegExp(`^[\\d.]+(%|${n % 2 ? "vh" : "vw"})$`).test(value) ? Number.parseFloat(value) : -1;
  return screen
    .filter(({ props }) => ["absolute", "fixed"].includes(props.style?.position))
    .map(({ props: { style }, ignoresInput }) => ({
      ignoresInput,
      box: [style.left, style.top, style.width, style.height].map(side),
    }))
    .filter(({ box }) => !box.includes(-1) && box.join() !== "0,0,100,100");
}

const DEFAULT_BOX = [10, 20, 80, 60];

async function editing(t, { busy = false } = {}) {
  const app = await ship(t);
  app.view.busy = busy;
  t.after(() => app.plugin.onDismount());
  await app.render();
  app.view.calls = [];
  const boxes = () => outlines(app.view.screen).map(({ box }) => box);
  const act = async (label, event, value) => {
    app.field(label)[event](value);
    await app.render();
  };
  const slide = (label, value) => act(label, "onChange", value);
  const press = (label) => act(label, "onClick");
  const edit = () => act("Area to read", "onChange", { data: "custom" });
  return { ...app, slide, press, edit, boxes };
}

test("the area being edited is outlined over the idle game and follows the sliders", async (t) => {
  const { edit, slide, ticks, boxes, view } = await editing(t);
  assert.deepEqual(boxes(), []);
  await edit();
  assert.deepEqual(boxes(), [DEFAULT_BOX]);
  await slide("Width", 50);
  await slide("Left", 35);
  assert.deepEqual(boxes(), [[35, 20, 50, 60]]);
  assert.ok(outlines(view.screen)[0].ignoresInput, "the outline must not intercept input");
  assert.deepEqual(view.layers, [1], "only the notification layer leaves input alone");
  for (const tick of ticks) tick();
  await settle();
  const reads = ["available", "catalog", "profile", "input_devices"];
  assert.deepEqual(
    view.calls.filter((method) => !reads.includes(method)),
    [],
    "editing must not start, poll or capture",
  );
});

test("the crop editor keeps fixed coordinates readable at both limits", async (t) => {
  const { edit, slide, field, boxes } = await editing(t);
  await edit();
  await slide("Left", 0);
  await slide("Width", 100);
  assert.equal(field("Left"), undefined);
  assert.ok(field("Left · 0%"));
  await slide("Width", 5);
  await slide("Left", 95);
  assert.equal(field("Width"), undefined);
  assert.ok(field("Width · 5%"));
  await slide("Left", 0);
  assert.equal(field("Width").max, 100);
  assert.deepEqual(boxes(), [[0, 20, 5, 60]]);
});

test("the outline goes away with the edit and does not come back", async (t) => {
  const endings = {
    cancel: ({ press }) => press("Cancel"),
    confirm: ({ press }) => press("Confirm area"),
    "panel closed": ({ view }) => (view.visible = false),
    "panel unmounted": ({ view }) => (view.mounted = false),
    "another game": ({ switchGame }) => switchGame(456),
    "game closed": ({ switchGame }) => switchGame(null),
  };
  for (const [name, end] of Object.entries(endings))
    await t.test(name, async (t) => {
      const app = await editing(t);
      await app.edit();
      assert.deepEqual(app.boxes(), [DEFAULT_BOX]);
      await end(app);
      await app.render();
      assert.deepEqual(app.boxes(), []);
      app.view.visible = app.view.mounted = true;
      await app.switchGame(123);
      assert.deepEqual(app.boxes(), []);
    });
});

test("changing language keeps the current game’s area edit", async (t) => {
  const { field, edit, slide, render, boxes } = await editing(t);
  await edit();
  await slide("Top", 5);
  field("Translate to").onChange({ data: "fr" });
  await render();
  assert.equal(field("Translate to").selectedOption, "fr");
  assert.deepEqual(boxes(), [[10, 5, 80, 60]]);
});

test("a profile load error removes the guide when its controls disappear", async (t) => {
  const { field, edit, render, boxes, view } = await editing(t);
  await edit();
  assert.deepEqual(boxes(), [DEFAULT_BOX]);
  view.fail = "profile";
  field("Translate to").onChange({ data: "fr" });
  await render();
  assert.equal(field("Area to read"), undefined);
  assert.deepEqual(boxes(), []);
});

test("a temporary catalog outage during an install leaves the area editable", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { edit, render, boxes, view } = await editing(t, { busy: true });
  await edit();
  view.fail = "catalog";
  t.mock.timers.tick(500);
  await render();
  assert.ok(view.calls.includes("catalog"));
  assert.deepEqual(boxes(), [DEFAULT_BOX]);
});

test("focus change clears the guide before the panel’s next game poll", async (t) => {
  const { edit, render, boxes, view } = await editing(t);
  await edit();
  assert.deepEqual(boxes(), [DEFAULT_BOX]);
  DFL.Router.MainRunningApp = { appid: 456, display_name: "B" };
  view.focusEvent({ focusedApp: DFL.Router.MainRunningApp });
  await render();
  assert.deepEqual(boxes(), []);
});

test("neither a confirmed area nor a draft reaches another game", async (t) => {
  const { edit, field, press, slide, switchGame, boxes } = await editing(t);
  await edit();
  await slide("Height", 40);
  await press("Confirm area");
  await press("Edit area");
  await slide("Top", 5);
  assert.deepEqual(boxes(), [[10, 5, 80, 40]]);
  await switchGame(456);
  assert.equal(field("Area to read").selectedOption, "whole");
  await edit();
  assert.deepEqual(boxes(), [DEFAULT_BOX]);
  await switchGame(123);
  await press("Edit area");
  assert.deepEqual(boxes(), [[10, 20, 80, 40]], "only the confirmed area survives");
});

test("recorded shortcuts show button names and On input ignores motion", async (t) => {
  const { plugin, field, view, render } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  field("Reading preset").onChange({ data: -2 });
  await render();
  assert.equal(field("Enhanced OCR").checked, false);
  field("Enhanced OCR").onChange(true);
  await render();
  field("Record shortcut").onClick();
  await render();
  view.buttonEvent(0, 4, true);
  view.buttonEvent(0, 2, true);
  view.buttonEvent(0, 4, false);
  await render();
  assert.ok(field("Hide shortcut").rgOptions.some((v) => v.label === "D-pad up + X"));
  field("Confirm offline play").onChange(true);
  await render();
  field("Start").onClick();
  await render();
  assert.equal(view.started.onInput, true);
  assert.equal(view.started.enhancedOCR, true);
  view.focusEvent({ focusedApp: { appid: 123 } });
  await settle();
  const beats = () => view.calls.filter((m) => m === "heartbeat").length;
  const before = beats();
  for (const id of [14, 19, 24, 26, 38, 40, 42, 43]) view.buttonEvent(0, id, true);
  assert.equal(beats(), before);
  view.buttonEvent(0, 1, true);
  view.buttonEvent(0, 1, true);
  assert.equal(beats(), before + 1);
  view.buttonEvent(0, 4, true);
  view.buttonEvent(0, 2, true);
  await settle();
  assert.equal(view.calls.filter((m) => m === "suspend").length, 1);
});

test("one shortcut opens Ludoglot before a session and stops it during one", async (t) => {
  const { plugin, field, view, render, ticks, settings } = await ship(t);
  t.after(() => plugin.onDismount());
  const controller = plugin.content.props.controller;
  const chord = () => {
    view.buttonEvent?.(0, 30, true);
    view.buttonEvent?.(0, 9, true);
    view.buttonEvent?.(0, 9, false);
    view.buttonEvent?.(0, 30, false);
  };
  const tick = async () => {
    for (const fn of ticks) fn();
    await settle();
  };
  await render();
  view.focusEvent({ focusedApp: { appid: 123 } });
  await tick();
  assert.equal(view.buttonEvent, undefined, "nothing listens until a shortcut is chosen");
  controller.drafts.set(123, { ...settings, band: "whole", sessionShortcut: [30, 9] });
  await tick();
  chord();
  assert.deepEqual(view.opened, [999]);
  assert.ok(!view.calls.includes("start"), "the shortcut never confirms by itself");
  view.focusEvent({ focusedApp: { appid: 0 } });
  chord();
  assert.equal(view.opened.length, 1, "another window has the buttons");
  view.focusEvent({ focusedApp: { appid: 123 } });
  await controller.start(123, true, controller.drafts.get(123));
  await tick();
  chord();
  await settle();
  assert.equal(controller.snapshot().active, false);
  assert.equal(view.opened.length, 1);
  assert.ok(view.calls.includes("stop"));
  await render();
  assert.ok(field("Open or stop shortcut"));
});

test("the shortcut of a saved profile works before the panel is opened", async (t) => {
  const { plugin, settings, view, ticks } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.sessionShortcut = "lower";
  view.fail = "profile";
  view.focusEvent({ focusedApp: { appid: 123 } });
  await settle();
  view.fail = undefined;
  for (let n = 0; n < 5; n++) for (const fn of ticks) fn();
  assert.equal(view.calls.filter((m) => m === "profile").length, 1, "no request at every tick");
  view.focusEvent({ focusedApp: { appid: 123 } });
  await settle();
  for (const fn of ticks) fn();
  view.buttonEvent(0, 32, true);
  view.buttonEvent(0, 33, true);
  assert.deepEqual(view.opened, [999]);
});

test("a keyboard is added to the buttons, and similar combinations are refused", async (t) => {
  const { plugin, field, view, render, ticks } = await ship(t);
  t.after(() => plugin.onDismount());
  view.devices = ["Keyboard"];
  const draft = () => plugin.content.props.controller.drafts.get(123);
  const press = async (label, chord) => {
    field(label).onClick();
    await render();
    view.chord = chord;
    for (let n = 0; n < 3; n++) {
      for (const fn of ticks) fn();
      await render();
    }
  };
  await render();
  await render();
  await press("Record on device", [29, 20]);
  assert.deepEqual(draft().deviceKeys, { pauseShortcut: [29, 20] });
  assert.equal(field("Hide shortcut").selectedOption, "lower");
  assert.match(field("Remove device combination").description, /Ctrl \+ T/);
  await press("Record on device", [29, 20, 30]);
  assert.deepEqual(draft().deviceKeys, { pauseShortcut: [29, 20] });
  const problem = view.elements.find((el) => el.props.role === "status").props.children;
  assert.match(problem, /Too similar to the combination of “Hide shortcut”/);
  field("Remove device combination").onClick();
  await render();
  assert.deepEqual(draft().deviceKeys, {});
});

test("Google Translate needs no model list and cannot follow the story", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  field("Provider").onChange({ data: "google" });
  await render();
  assert.equal(field("Cloud Translation API key").bIsPassword, true);
  assert.equal(field("Character limit per session").selectedOption, 10000);
  field("Character limit per session").onChange({ data: 1000 });
  await render();
  assert.equal(field("Character limit per session").selectedOption, 1000);
  assert.equal(field("One model for everything"), undefined);
  assert.equal(field("Model ID"), undefined);
  field("Cloud Translation API key").onChange({ target: { value: "fake" } });
  await render();
  assert.equal(field("Start").description, "Allow text sharing.");
  assert.equal(
    view.elements.filter(
      (e) => e.props.label === "Provider" && e.props.rgOptions.some((o) => o.data === "google"),
    ).length,
    1,
  );
});

test("a saved key returns for every role and changes only when the user edits it", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const server = { token: "", base: "http://192.168.1.20:11434/v1" };
  view.accounts = { openai: { token: "fake-one", base: "" }, compatible: server };
  await render();
  const providers = () => view.elements.filter((e) => e.props.label === "Provider");
  providers()[0].props.onChange({ data: "openai" });
  await render();
  assert.equal(field("API key").value, "fake-one");
  providers()[1].props.onChange({ data: "compatible" });
  await render();
  assert.equal(field("API endpoint").value, server.base);
  providers()[1].props.onChange({ data: "gemini" });
  await render();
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
  assert.match(field("API key").description, /Could not save/);
  view.rejectAccounts = false;
  field("API key").onChange({ target: { value: "" } });
  await render();
  t.mock.timers.tick(800);
  await render();
  assert.deepEqual(view.savedAccounts.at(-1), ["openai", "", ""]);
  assert.match(field("API key").description, /Saved on this Deck/);
});

test("the translations of a game are kept or cleared from the panel", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await render();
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
