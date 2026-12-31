import assert from "node:assert/strict";
import { setImmediate as settle } from "node:timers/promises";

export const SETTINGS = "/ludoglot/settings";
export const AREA = "/ludoglot-area";

export function event(button, is_repeat = false) {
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

export /** Every text on screen, also when it is split in more elements. */
function words(view) {
  const inside = (node) =>
    Array.isArray(node)
      ? node.map(inside).join("")
      : typeof node === "object"
        ? inside(node?.props?.children ?? "")
        : ["string", "number"].includes(typeof node)
          ? String(node)
          : "";
  return view.elements
    .flatMap(({ label, props }) => [label, props.description, inside(props.children)])
    .join("\n");
}

let copies = 0;
// Drive the shipped panel, page and overlay without a Steam client. Run effects after rendering.
export async function ship(t) {
  const routes = new Map();
  const view = {
    visible: true,
    mounted: true,
    calls: [],
    opened: [],
    layers: [],
    routes,
    /** The pages of Steam opened over the game, the one in front last. */
    stack: [],
    get path() {
      return view.stack.at(-1);
    },
  };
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
    message: "",
    messageModel: "",
    progress: 0,
    sources: Object.fromEntries("en ja de pl it".split(" ").map((lang) => [lang, lang])),
    targets: Object.fromEntries(
      "it en es fr de pt nl pl tr ja ko".split(" ").map((lang) => [lang, lang]),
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
  let surfaceName;
  const api = {
    _version: 3,
    useQuickAccessVisible: () => surfaceName === "panel" && view.visible,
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
          panels: args[1] ? undefined : view.panels,
          refusal: view.refusal,
        };
      }
      if (method === "picture") {
        view.pictureGame = args[0];
        view.pictured = { path: view.path, visible: view.visible };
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
      if (method === "catalog") {
        view.catalogFor = args[0];
        if (view.holdCatalog) await delayed.promise;
        return {
          ...structuredClone(catalog),
          source: args[0],
          ...(view.busy && { busy: "qwen3" }),
        };
      }
      if (method === "install") {
        view.installs = [...(view.installs ?? []), args[0]];
        view.installed = args;
        Object.assign(catalog, {
          busy: args[0],
          messageModel: args[0],
          progress: 0,
          message: "Verifying and installing…",
        });
        // The work can end before anyone reads the catalog.
        if (view.ended) Object.assign(catalog, { busy: "", message: view.ended });
        if (view.loseReply) throw new Error("reply lost");
        return true;
      }
      if (method === "cancel_install") {
        Object.assign(catalog, { busy: "", message: "Download canceled" });
        return true;
      }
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
            settings: { ...settings, offline: false, target: "ja", delay: 0, band: "middle" },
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
      addRoute: (path, component) => routes.set(path, component),
      removeRoute: (path) => routes.delete(path),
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
    Apps: {
      RegisterForAppDetails: (_id, heard) => {
        view.steamLanguage = (strShortName) => heard({ selectedLanguage: { strShortName } });
        return { unregister() {} };
      },
    },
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
      NavigateToRunningApp(replace) {
        if (view.path === undefined) return;
        if (replace) view.stack.pop();
        view.stack.push(undefined);
      },
      WindowStore: {
        GamepadUIMainWindowInstance: {
          Navigate(path, replace) {
            if (replace) view.stack.pop();
            view.stack.push(path);
          },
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
        view.visible = false;
      },
      Navigate(path) {
        view.stack.push(path);
      },
      // Steam goes back later, from the page that is open by then.
      NavigateBack() {
        queueMicrotask(() => view.stack.pop());
      },
      OpenQuickAccessMenu(tab) {
        view.opened.push(tab);
        view.visible = true;
      },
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
    "SliderField",
  ])
    DFL[type] = type;
  // As in Steam: a section is known by its route and by nothing else, the open one is the one
  // whose route matches the path, or else the first, and the others are reached through the path.
  DFL.SidebarNavigation = function SidebarNavigation({ pages }) {
    const sections = pages.filter((p) => p !== "separator" && p.visible !== false);
    const open = sections.find(({ route }) => route && view.path?.startsWith(route)) ?? sections[0];
    const go = (route) => {
      if (route !== open.route) view.stack[view.stack.length - 1] = route;
    };
    view.sections = sections.map((p) => ({
      title: p.title,
      icon: p.icon,
      open: p === open,
      select: () => go(p.route),
    }));
    return { type: "section", key: open.route, props: { children: open.content } };
  };
  // React keeps an element, and the focus on it, while its path stays the same.
  function draw(node, out, passive = false, parent = "") {
    if (!node || typeof node !== "object") return;
    if (Array.isArray(node)) {
      node.forEach((child, n) => {
        draw(child, out, passive, `${parent}/${child?.key ?? n}`);
      });
      return;
    }
    const { type, props } = node;
    const path = `${parent}/${node.key ?? ""}${type?.name ?? type}`;
    if (typeof type === "function") {
      const menu = type.name === "Select";
      if (menu) out.push(node);
      used.add(path);
      slots = contexts[path] ??= [];
      i = 0;
      return draw(type(props), out, passive, path);
    }
    if (props.ref && ["DialogButton", "ButtonItem"].includes(type))
      props.ref.current = { focus: () => (view.focused = props.children) };
    const pointer = props.style?.pointerEvents;
    const ignoresInput = pointer ? pointer === "none" : passive;
    // A menu already has the label of its field.
    const label =
      props.label ??
      (type === "fieldset" || props.role === "group" ? props["aria-label"] : undefined);
    out.push({
      ...node,
      path,
      label,
      ignoresInput,
      props: type === "Field" ? { ...props, label: "" } : props,
    });
    for (const part of ["icon", "label", "description"])
      draw(props[part], out, ignoresInput, `${path}/${part}`);
    const start = out.length;
    draw(props.children, out, ignoresInput, path);
    if (props.ref && type === "div" && out.slice(start).some((n) => n.type === "DialogButton")) {
      props.ref.current = {
        addEventListener: () => {},
        removeEventListener: () => {},
        // Menus focus a button by its attributes, sometimes inside a particular row.
        querySelector(selector) {
          let parent = path;
          for (const part of selector.split(" ")) {
            const [key, value] = part.slice(1, -1).split("=");
            const match = out.find(
              (el) =>
                el.path?.startsWith(`${parent}/`) &&
                key in el.props &&
                (value === undefined || String(el.props[key]) === value),
            );
            if (!match) return null;
            parent = match.path;
          }
          return { focus: () => (view.focusPath = parent) };
        },
      };
    }
  }
  const at = (path) => view.path === path || view.path?.startsWith(`${path}/`);
  async function render() {
    for (let n = 0; n < 3; n++) {
      pending = [];
      used = new Set();
      const surface = (node, name) => {
        const out = [];
        surfaceName = name;
        draw(node, out, false, name);
        return out;
      };
      // Decky shows a page for its own path and for every path below it.
      const route = (path) => surface(at(path) && { type: routes.get(path), props: {} }, path);
      view.sections = [];
      const panel = surface(view.mounted && plugin.content, "panel");
      const page = route(SETTINGS);
      view.picker = route(AREA);
      view.screen = surface({ type: Overlay, props: {} }, "screen");
      // What the player sees: the panel covers the page.
      view.elements = at(SETTINGS) && !view.visible ? page : panel;
      view.layout?.mount([...panel, ...page, ...view.screen]);
      for (const name of Object.keys(contexts).filter((key) => !used.has(key))) {
        for (const hook of contexts[name]) hook?.cleanup?.();
        delete contexts[name];
      }
      for (const effect of pending) effect();
      await settle();
    }
  }
  const field = (label) =>
    view.elements.find(
      (el) =>
        el.props.label === label || el.props.children === label || el.props["aria-label"] === label,
    )?.props;
  /** Leave the page, if it is open, and open the narrow panel over the game. */
  field.panel = async () => {
    if (at(SETTINGS)) DFL.Navigation.NavigateBack();
    view.visible = true;
    await render();
  };
  /** Go to a section of the page as a player does: from the panel, with "Settings". */
  field.open = async (name) => {
    if (!at(SETTINGS) || view.visible) {
      await field.panel();
      assert.ok(field("Settings"), "no “Settings” in the panel");
      field("Settings").onClick();
      await render();
    }
    const section = view.sections.find(({ title }) => title === name);
    assert.ok(section, `no section “${name}” in the page`);
    if (!section.open) section.select();
    await render();
  };
  const inside = ({ path }) =>
    view.elements.filter((n) => n.path === path || n.path?.startsWith(`${path}/`));
  const texts = (el) =>
    inside(el).flatMap(({ label, props }) =>
      [label, props.description, props.children]
        .flat()
        .filter((text) => ["string", "number"].includes(typeof text))
        .map(String),
    );
  const press = async (el) => {
    const { props } = inside(el).find((n) => n.props.onClick ?? n.props.onActivate) ?? {};
    assert.ok(props && !props.disabled, `nothing to press in “${texts(el).join(" ")}”`);
    (props.onClick ?? props.onActivate)(event());
    await render();
  };
  const row = (role) => view.elements.find((n) => n.path && n.label === role);
  const listbox = () => view.elements.find((n) => n.props.role === "listbox");
  /** The choices on screen, each with its words, in the order in which they are read. */
  field.choices = () =>
    listbox()
      ? inside(listbox())
          .filter((n) => n.props.role === "option")
          .map((el) => ({
            name: texts(el)[0],
            text: texts(el).join(" "),
            current: el.props["aria-selected"] === true,
            press: () => press(el),
          }))
      : [];
  field.listed = () => (listbox() ? texts(listbox()) : []);
  /** Open the list of "Translation" or "Context" in the section "Model". */
  field.list = async (role) => {
    assert.ok(row(role), `no row “${role}”`);
    await press(row(role));
    assert.ok(field.choices().length, `“${role}” shows no choices`);
  };
  field.choose = async (role, name) => {
    await field.list(role);
    const option = field.choices().find((o) => o.name === name);
    assert.ok(option, `no choice “${name}” for “${role}”`);
    await option.press();
  };
  /** What a row says is chosen now. */
  field.current = (role) => {
    assert.ok(row(role), `no row “${role}”`);
    return texts(row(role)).slice(1).join(" ");
  };
  /** B goes to what is open inside, then to the page, then to Steam. */
  field.back = async () => {
    const pressed = event();
    for (const { props } of view.elements.filter((n) => n.props.onCancelButton).reverse()) {
      if (!pressed.stopped) props.onCancelButton(pressed);
    }
    if (!pressed.stopped) DFL.Navigation.NavigateBack();
    await render();
  };
  field.button = (label) =>
    view.elements.find((n) => n.type === "ButtonItem" && label.test(n.props.children));
  field.focus = (label) => {
    const button = field.button(label);
    view.focused = button.props.children;
    for (const el of view.elements) if (button.path.startsWith(el.path)) el.props.onFocus?.();
  };
  field.pad = () => view.picker.find((n) => n.type === "Focusable")?.props;
  const switchGame = async (appid) => {
    DFL.Router.MainRunningApp = appid ? { appid, display_name: String(appid) } : undefined;
    for (const tick of ticks) tick();
    await render();
  };
  return {
    catalog,
    contexts,
    delayed,
    field,
    plugin,
    pulses,
    render,
    settings,
    switchGame,
    ticks,
    view,
  };
}
