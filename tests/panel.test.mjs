import { test } from "node:test";
import assert from "node:assert/strict";
import { setImmediate as settle } from "node:timers/promises";
// Drive the shipped panel without a Steam client. Run effects after rendering.
test("a delayed profile cannot inherit a different game's language or settings", async (t) => {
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
    targets: Object.fromEntries("it es fr de pt nl pl tr ja ko".split(" ").map((lang) => [lang, lang])),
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
  let slow = false;
  const api = {
    _version: 3,
    useQuickAccessVisible: () => true,
    call: async (method, ...args) => {
      if (method === "available") return true;
      if (method === "catalog") return catalog;
      if (method === "profile") {
        if (args[0] === 456)
          return {
            settings: { ...settings, target: "ja", delay: 0, band: "middle" },
            rules: { Sword: "剣" },
          };
        if (slow) await delayed.promise;
        return { settings, rules: args[1] === "fr" ? { Guild: "Guilde" } : {} };
      }
    },
    routerHook: { addGlobalComponent() {}, removeGlobalComponent() {} },
  };
  globalThis.window = {
    __DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit: { connect: () => api },
  };
  globalThis.SP_JSX = {
    jsx: (type, props, key) => ({ type, props, key }),
    jsxs: (type, props, key) => ({ type, props, key }),
  };
  globalThis.SP_REACT = { useSyncExternalStore: (s, get) => get() };
  const listen = () => ({ unregister() {} });
  globalThis.SteamClient = {
    System: { UI: { RegisterForFocusChangeEvents: listen }, RegisterForOnSuspendRequest: listen },
  };
  globalThis.DFL = {
    Router: {
      MainRunningApp: { appid: 123, display_name: "Fixture" },
      WindowStore: { GamepadUIMainWindowInstance: { MenuStore: { IsAnySideMenuVisible: () => false } } },
    },
    findModuleExport: () => () => {},
  };
  const { default: init } = await import("../dist/index.js");
  const plugin = init();

  const contexts = {};
  let slots, i, pending;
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
  for (const type of [
    "PanelSection",
    "PanelSectionRow",
    "DropdownItem",
    "ToggleField",
    "ButtonItem",
    "TextField",
  ])
    DFL[type] = type;
  let elements;
  function draw(node) {
    if (!node || typeof node !== "object") return;
    if (Array.isArray(node)) return node.forEach(draw);
    const { type, props } = node;
    if (typeof type === "function") {
      slots = contexts[type.name + (node.key ?? "")] ??= [];
      i = 0;
      return draw(type(props));
    }
    elements.push(node);
    draw(props.children);
  }
  async function render() {
    for (let n = 0; n < 3; n++) {
      pending = [];
      elements = [];
      draw(plugin.content);
      pending.forEach((fn) => fn());
      await settle();
    }
  }
  const field = (label) =>
    elements.find((el) => el.props.label === label || el.props.children === label)?.props;
  try {
    await render();
    assert.equal(field("Traduci in").rgOptions.length, 10);
    assert.equal(field("Modello locale").rgOptions.length, 3);
    assert.equal(field("Avvia").disabled, true);
    field("Traduci in").onChange({ data: "fr" });
    await render();
    DFL.Router.MainRunningApp = { appid: 456, display_name: "B" };
    for (const tick of ticks) tick();
    await render();
    assert.equal(field("Traduci in").selectedOption, "ja");
    slow = true;
    DFL.Router.MainRunningApp = { appid: 123, display_name: "A" };
    for (const tick of ticks) tick();
    await render();
    field("Attendi 5 secondi")?.onChange(true);
    delayed.resolve();
    await render();
    assert.equal(field("Traduci in").selectedOption, "fr");
    assert.equal(field("Area da leggere").selectedOption, "bottom");
    assert.ok(field("Regola").rgOptions.some((r) => r.data === "Guild"));
    field("Provider").onChange({ data: "gemini" });
    await render();
    field("Chiave API").onChange({ target: { value: "synthetic" } });
    await render();
    const consent = "Autorizzo l’invio per questa sessione";
    field(consent).onChange(true);
    await render();
    field("Area da leggere").onChange({ data: "middle" });
    await render();
    assert.equal(field(consent).checked, false);
    for (const [key, list] of Object.entries(contexts)) {
      for (const hook of list) hook?.cleanup?.();
      delete contexts[key];
    }
    await render();
    assert.equal(field("Chiave API").value, "synthetic");
    assert.ok(!JSON.stringify([...plugin.content.props.controller.drafts]).includes("synthetic"));
    const switchGame = async (appid) => {
      DFL.Router.MainRunningApp = { appid, display_name: String(appid) };
      for (const tick of ticks) tick();
      await render();
    };
    await switchGame(456);
    assert.equal(field("Provider").selectedOption, "local");
    field("Provider").onChange({ data: "codex" });
    await render();
    await switchGame(123);
    assert.equal(field("Provider").selectedOption, "gemini");
    assert.equal(field("Chiave API").value, "");
    await switchGame(456);
    assert.equal(field("Provider").selectedOption, "codex");
    assert.equal(field(consent).checked, false);
  } finally {
    for (const list of Object.values(contexts)) for (const hook of list) hook?.cleanup?.();
    plugin.onDismount();
    assert.equal(plugin.content.props.controller.connections, undefined);
  }
});
