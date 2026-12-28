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
          stage: args[1] ? undefined : view.stage,
          blocks: args[1] ? undefined : view.blocks,
        };
      }
      if (method === "picture") {
        view.pictureGame = args[0];
        return view.picture ?? "";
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
      if (method === "opening") {
        view.listening = args;
        const pressed = view.pressed;
        view.pressed = false;
        return !!pressed;
      }
      if (method === "save_profile") {
        view.profiles = [...(view.profiles ?? []), args];
        if (view.answers) return view.answers.shift().promise;
        return !view.rejectProfile;
      }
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
        view.asked = args;
        if (view.dictionary) return { settings, ...view.dictionary };
        if (args[0] === 456)
          return {
            settings: { ...settings, target: "ja", delay: 0, band: "middle" },
            rules: { Sword: "剣" },
          };
        if (view.slow) await delayed.promise;
        return {
          settings: view.options ? { ...settings, options: view.options } : settings,
          rules: args[1] === "fr" ? { Guild: "Guilde" } : {},
        };
      }
    },
    routerHook: {
      addRoute(path, component) {
        assert.equal(path, "/ludoglot-area");
        view.route = component;
      },
      removeRoute() {
        view.route = undefined;
      },
      addGlobalComponent: (_name, component) => {
        Overlay = component;
      },
      removeGlobalComponent() {},
    },
  };
  globalThis.window = {
    innerWidth: 854,
    innerHeight: 534,
    addEventListener() {},
    removeEventListener() {},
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
    NavEntryPositionPreferences: { PREFERRED_CHILD: 4 },
    GamepadButton: { DIR_UP: 9, DIR_DOWN: 10, DIR_LEFT: 11, DIR_RIGHT: 12 },
    Navigation: {
      CloseSideMenus() {
        view.closed = true;
      },
      Navigate(path) {
        view.path = path;
      },
      NavigateBack() {
        view.path = undefined;
      },
      OpenQuickAccessMenu: (tab) => view.opened.push(tab),
    },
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
    "Focusable",
    "DialogButton",
    "PanelSection",
    "PanelSectionRow",
    "Field",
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
      const menu = type.name === "Select";
      if (menu) out.push(node);
      const id = node.key ?? (menu ? props.label : "");
      const name = (out === view.screen ? "screen " : "") + type.name + id;
      used.add(name);
      slots = contexts[name] ??= [];
      i = 0;
      return draw(type(props), out, passive);
    }
    const pointer = props.style?.pointerEvents;
    const ignoresInput = pointer ? pointer === "none" : passive;
    // A menu already has the label of its field.
    out.push({ ...node, ignoresInput, props: type === "Field" ? { ...props, label: "" } : props });
    draw(props.children, out, ignoresInput);
  }
  async function render() {
    for (let n = 0; n < 3; n++) {
      pending = [];
      view.elements = [];
      view.screen = [];
      used = new Set();
      if (view.mounted) draw(plugin.content, view.elements);
      view.picker = [];
      if (view.path) draw({ type: view.route, props: {} }, view.picker);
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
  field.tab = async (name) => {
    field(name).onClick();
    await render();
  };
  field.pad = () => view.picker.find((n) => n.type === "Focusable")?.props;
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
  await field.tab("Words");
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
  await field.tab("Play");
  await field.tab("Words");
  assert.ok(options().includes("Lake"));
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
  await field.tab("Words");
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
  await field.tab("Words");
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
  await field.tab("Words");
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
  await field.tab("Play");
  field("Translate to").onChange({ data: "fr" });
  await render();
  await field.tab("Words");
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

  await field.tab("Model");
  assert.ok(titles().includes("Translation") && titles().includes("Context analysis"));
  assert.equal(field("Remember the dialogue"), undefined);
  await field.tab("Screen");
  await set("Frequency and timeouts", true);
  assert.ok(field("OCR · interval (ms)"));
  assert.equal(field("Context · timeout (s)"), undefined);
  await set("Reading preset", { data: 0 });
  assert.equal(field("OCR · interval (ms)"), undefined);
  assert.ok(field("OCR · timeout (s)"));
  assert.ok(field("Translation · timeout (s)"));
  await field.tab("Model");
  await provider(1, "local");
  // Hy-MT3 cannot read the notes, so the second model checks its dialogue.
  assert.match(field("Remember the dialogue").description, /checks the dialogue/);
  assert.equal(field("Remember the dialogue").checked, true);
  await field.tab("Screen");
  await set("Frequency and timeouts", true);
  assert.ok(field("Context · interval (ms)"));
  await field.tab("Model");
  await set("Local model", { data: "qwen3" });
  assert.doesNotMatch(field("Remember the dialogue").description, /checks the dialogue/);
  assert.equal(field("Accept names automatically").disabled, true);
  await field.tab("Screen");
  await set("Frequency and timeouts", true);
  assert.ok(field("Context · interval (ms)"));
  await field.tab("Model");
  await set("Remember the dialogue", false);
  await field.tab("Screen");
  await set("Frequency and timeouts", true);
  assert.equal(field("Context · interval (ms)"), undefined);
  await field.tab("Model");
  await set("Suggest names", true);
  assert.equal(field("Accept names automatically").disabled, false);
  await field.tab("Screen");
  await set("Frequency and timeouts", true);
  assert.ok(field("Context · interval (ms)"));
  await field.tab("Model");
  await provider(1, "joint");
  await field.tab("Screen");
  await set("Frequency and timeouts", true);
  assert.equal(field("Context · timeout (s)"), undefined);
  await field.tab("Model");
  assert.ok(field("Remember the dialogue"));
  await field.tab("Play");
  await set("Translate to", { data: "fr" });
  await field.tab("Model");
  assert.equal(field("Local model").selectedOption, "qwen3");
});

test("a single model restores the other roles and asks for the consent again", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  await render();
  await field.tab("Model");
  field("Provider").onChange({ data: "gemini" });
  await render();
  field("One model for everything").onChange(true);
  await render();
  assert.ok(field("Remember the dialogue"));
  assert.equal(view.elements.filter((e) => e.props.label === "Provider").length, 1);
  await field.tab("Play");
  field("Allow text sharing for this session").onChange(true);
  await render();
  await field.tab("Model");
  field("One model for everything").onChange(false);
  await render();
  await field.tab("Play");
  assert.equal(field("Allow text sharing for this session").checked, false);
  await field.tab("Model");
  assert.equal(field("Remember the dialogue"), undefined);
});

test("a saved custom interval stays selectable and a preset changes the effective timings", async (t) => {
  const { field, plugin, render, settings } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.options = { timing: { ocr: [375, 11] } };
  await render();
  await field.tab("Screen");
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
  await field.tab("Keys");
  assert.ok(field("Translate"));
  await field.tab("Screen");
  field("Reading preset").onChange({ data: 250 });
  await render();
  assert.equal(field("Reading preset").selectedOption, 250);
  await field.tab("Keys");
  assert.equal(field("Translate"), undefined);
});

test("the appearance of a game reaches the session", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  settings.options = { baseStyle: { font: "serif", size: 24 } };
  await render();
  await field.tab("Model");
  field("Provider").onChange({ data: "codex" });
  await render();
  await field.tab("Play");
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
  await field.tab("Model");
  view.elements.filter((e) => e.props.label === "Provider")[1].props.onChange({ data: "codex" });
  await render();
  view.fail = "profile";
  await field.tab("Play");
  field("Translate to").onChange({ data: "fr" });
  await render();
  view.fail = undefined;
  field("Reload saved profile").onClick();
  await render();
  assert.equal(field("Allow text sharing for this session"), undefined);
  await field.tab("Model");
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
  await field.tab("Screen");
  assert.equal(field("Reading preset").selectedOption, 500);
  await field.tab("Model");
  view.elements.filter((e) => e.props.label === "Provider")[1].props.onChange({ data: "local" });
  await render();
  await field.tab("Screen");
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
    await field.tab("Model");
    assert.equal(field("Local model").rgOptions.length, 3);
    await field.tab("Play");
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
    await field.tab("Screen");
    field("Wait 5 seconds")?.onChange(true);
    delayed.resolve();
    await render();
    await field.tab("Play");
    assert.equal(field("Translate to").selectedOption, "fr");
    await field.tab("Screen");
    assert.equal(field("Choose area").description, "Entire screen");
    assert.equal(field("Reading preset").selectedOption, 500);
    field("Reading preset").onChange({ data: 0 });
    await render();
    await field.tab("Keys");
    assert.equal(field("Translate").selectedOption, "upper");
    field("Translate").onChange({ data: "lower" });
    await render();
    assert.equal(field("Translate").selectedOption, "lower");
    await field.tab("Words");
    assert.ok(field("Rule").rgOptions.some((r) => r.data === "Guild"));
    await field.tab("Model");
    field("Provider").onChange({ data: "gemini" });
    await render();
    field("API key").onChange({ target: { value: "synthetic" } });
    await render();
    const consent = "Allow text sharing for this session";
    await field.tab("Play");
    field(consent).onChange(true);
    await render();
    await field.tab("Screen");
    t.mock.timers.enable({ apis: ["setTimeout"] });
    field("Choose area").onClick();
    await render();
    await field.tab("Play");
    assert.equal(field(consent).checked, false);
    assert.equal(field("Confirm offline play").disabled, true);
    assert.match(field("Start").description, /Confirm or cancel/);
    t.mock.timers.tick(250);
    await render();
    field.pad().onOKButton(event());
    t.mock.timers.reset();
    await render();
    assert.equal(field("Confirm offline play").description, "Read the selected area");
    await field.tab("Model");
    for (const [key, list] of Object.entries(contexts)) {
      for (const hook of list) hook?.cleanup?.();
      delete contexts[key];
    }
    await render();
    assert.equal(field("API key").value, "synthetic");
    assert.equal(field("API key").type, "password");
    assert.ok(!JSON.stringify([...plugin.content.props.controller.drafts]).includes("synthetic"));
    await switchGame(456);
    assert.equal(field("Provider").selectedOption, "local");
    field("Provider").onChange({ data: "codex" });
    await render();
    await switchGame(123);
    assert.equal(field("Provider").selectedOption, "gemini");
    // The key belongs to the service, and the consent to the game.
    assert.equal(field("API key").value, "synthetic");
    await field.tab("Play");
    assert.equal(field(consent).checked, false);
    await switchGame(456);
    await field.tab("Model");
    assert.equal(field("Provider").selectedOption, "codex");
    await field.tab("Play");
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

function event(button, is_repeat = false) {
  return {
    detail: { button, is_repeat },
    stopPropagation() {
      this.stopped = true;
    },
    preventDefault() {
      this.prevented = true;
    },
  };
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
    await field.tab("Screen");
    view.calls = [];
    field("Choose area").onClick();
    assert.ok(view.closed);
    assert.ok(!view.calls.includes("picture"));
    t.mock.timers.tick(250);
    await render();
    assert.equal(view.path, "/ludoglot-area");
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

test("tabs remember the selection and restrict idle settings", async (t) => {
  const { field, view, switchGame, render, plugin } = await ship(t);
  t.after(() => plugin.onDismount());
  const tabs = () =>
    view.elements.filter((n) => n.props.role === "tab").map((n) => n.props.children);
  await render();
  assert.deepEqual(tabs(), ["Play", "Screen", "Keys", "Model", "Words"]);
  assert.equal(field("Reading preset"), undefined);
  await field.tab("Screen");
  view.mounted = false;
  await render();
  view.mounted = true;
  await render();
  assert.equal(field("Screen")["aria-selected"], true);
  const row = view.elements.find((n) => n.props.role === "tablist").props;
  assert.equal(row.navEntryPreferPosition, 4, "the controller enters at the open tab");
  const first = view.elements.filter((n) => n.props.role === "tab" && n.props.preferredFocus);
  assert.deepEqual(
    first.map((n) => n.props.children),
    ["Screen"],
  );
  await switchGame(null);
  assert.deepEqual(tabs(), ["Play", "Model"]);
  assert.equal(field("Start"), undefined);
  await field.tab("Model");
  assert.ok(field("Local catalog"));
  assert.equal(field("Provider"), undefined);
  await switchGame(123);
  field("Local model").onChange({ data: "qwen3" });
  await render();
  await field.tab("Play");
  assert.match(field("Start").description, /In Model, install/);
  await field.tab("Go to Model");
  assert.ok(field("Provider"));
  const ctl = plugin.content.props.controller;
  await ctl.start(123, true, ctl.settings);
  await render();
  assert.deepEqual(tabs(), []);
  assert.ok(field("Stop"));
  ctl.stop();
  await render();
  assert.equal(field("Model")["aria-selected"], true, "a session does not move the tab");
});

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
  assert.equal(list().length, 10);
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

test("every change is saved at once, and a closed panel keeps its place", async (t) => {
  const { field, view, render, plugin } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.tab("Screen");
  field("Font, colors and opacity").onChange(true);
  await render();
  field("Font").onChange({ data: "serif" });
  await render();
  const [id, saved] = view.profiles.at(-1);
  assert.equal(id, 123);
  assert.equal(saved.options.baseStyle.font, "serif");
  const read = () => view.calls.filter((name) => name === "profile").length;
  const before = read();
  view.visible = false;
  await render();
  view.visible = true;
  await render();
  assert.equal(field("Font").selectedOption, "serif", "the open section is still there");
  assert.equal(read(), before);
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
  await field.tab("Words");
  field("Glossary profile").onChange({ data: 0 });
  await render();
  const count = view.profiles.length;
  await field.tab("Screen");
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
  await field.tab("Screen");
  DFL.Router.WindowStore.GamepadUIMainWindowInstance.MenuStore.IsAnySideMenuVisible = () => true;
  field("Choose area").onClick();
  await switchGame(null);
  t.mock.timers.tick(100);
  await render();
  t.mock.timers.tick(250);
  await render();
  assert.ok(!view.calls.includes("picture"));
  assert.equal(view.path, undefined);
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
  await field.tab("Play");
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
  view.path = undefined;
  await render();
  assert.equal(drafts.size, 0);
  await edit();
  assert.deepEqual(box(), [10, 20, 80, 60]);
});
test("a profile failure cancels the selection but a catalog outage does not", async (t) => {
  const { view, edit, field, box, render } = await editing(t, { busy: true });
  await edit();
  view.fail = "catalog";
  t.mock.timers.tick(500);
  await render();
  assert.ok(view.calls.includes("catalog"));
  assert.deepEqual(box(), [10, 20, 80, 60]);
  view.fail = "profile";
  await field.tab("Play");
  field("Translate to").onChange({ data: "fr" });
  await render();
  assert.equal(box(), undefined);
  assert.ok(field("Reload saved profile"));
});

test("recorded shortcuts show button names and On input ignores motion", async (t) => {
  const { plugin, field, view, render } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.tab("Screen");
  field("Reading preset").onChange({ data: -2 });
  await render();
  assert.equal(field("Enhanced OCR").checked, false);
  field("Enhanced OCR").onChange(true);
  await render();
  await field.tab("Keys");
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
  await field.tab("Play");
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
  await field.tab("Keys");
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
  await field.tab("Keys");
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
  assert.deepEqual(labels, ["Record buttons…", "L5 + R5", "L4 + R4", "None"]);
  field("Hide/show").onChange({ data: "remove" });
  await render();
  assert.deepEqual(draft().deviceKeys, {});
});

test("a preset that Hide/show would move to cannot be the one of another action", async (t) => {
  const { plugin, field, view, render } = await ship(t);
  t.after(() => plugin.onDismount());
  const draft = () => plugin.content.props.controller.drafts.get(123);
  await render();
  await field.tab("Screen");
  field("Reading preset").onChange({ data: 0 });
  await render();
  await field.tab("Keys");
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
});

test("Google Translate needs no model list and cannot follow the story", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.tab("Model");
  field("Provider").onChange({ data: "google" });
  await render();
  assert.equal(field("Cloud Translation API key").type, "password");
  assert.equal(field("Character limit per session").selectedOption, 10000);
  field("Character limit per session").onChange({ data: 1000 });
  await render();
  assert.equal(field("Character limit per session").selectedOption, 1000);
  assert.equal(field("One model for everything"), undefined);
  assert.equal(field("Model ID"), undefined);
  field("Cloud Translation API key").onChange({ target: { value: "fake" } });
  await render();
  await field.tab("Play");
  assert.equal(field("Start").description, "Allow text sharing.");
  await field.tab("Model");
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
  await field.tab("Model");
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
  assert.deepEqual(view.asked, [123, "", undefined], "the glossary is the saved one");
  await field.tab("Model");
  for (const { props } of view.elements.filter((e) => e.props.label === "API key")) {
    props.onChange({ target: { value: "fake" } });
    await render();
  }
  assert.equal(field("API key").value, "fake");
  assert.equal(view.profiles, undefined);
});

test("the translations of a game are kept or cleared from the panel", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await render();
  await field.tab("Words");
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
