import assert from "node:assert/strict";
import { test } from "node:test";
import { AREA, SETTINGS, ship, words } from "./steam.mjs";

const HY = "Hy-MT3 1.8B";
const FREE_GOOGLE = "Google Translate (free, unofficial)";
const SHARING = "Allow text sharing for this session";
const titles = ({ sections }) => sections.map(({ title }) => title);
const saved = (view) => view.profiles.at(-1);
/** Offer every model that the plugin can download. Only Hy-MT3 is installed. */
function everyModel(catalog) {
  const sizes = { "qwen3-1.7b": 1.8e9, "qwen3-4b": 2.5e9, "gemma4-e2b": 3.1e9, qwen3: 639e6 };
  for (const [id, size] of Object.entries(sizes))
    catalog.models[id] = { ...catalog.models.qwen3, size, needed: size, installed: false };
}

test("the panel only has what is needed to play, and Settings comes after the main button", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  await render();
  assert.ok(!view.elements.some((n) => n.props.role === "tab"), "no tabs");
  for (const label of ["When to translate", "Translate to", "Confirm offline play", "Start"])
    assert.ok(field(label), label);
  assert.match(words(view), /L4 \+ R4 · Translate/);
  for (const label of ["Choose area", "Font", "Hide/show", "Other downloads", "Glossary profile"])
    assert.equal(field(label), undefined, label);
  const place = (name) => view.elements.findIndex((n) => n.props.children === name);
  assert.ok(place("Settings") > place("Start"));

  await plugin.content.props.controller.start(123, true, { ...settings, band: "whole" });
  await render();
  assert.ok(field("Stop"));
  for (const label of ["Settings", "When to translate"])
    assert.equal(field(label), undefined, label);
});

test("Settings opens a page with every other setting in its section, and B goes back to the game", async (t) => {
  const { field, plugin, render, settings, view } = await ship(t);
  t.after(() => plugin.onDismount());
  settings.manual = true;
  await render();
  field("Settings").onClick();
  await render();
  assert.equal(view.path, `${SETTINGS}/model`);
  assert.equal(view.visible, false, "the side menu is closed");
  assert.deepEqual(titles(view), ["Model", "Reading", "Look", "Keys", "Words"]);
  assert.ok(view.sections.every(({ icon }) => icon));
  for (const [section, ...labels] of [
    ["Model", "Translation", "Context", "Other downloads"],
    ["Reading", "Choose area", "Enhanced OCR", "Advanced"],
    ["Look", "Font", "Text size", "Text color", "Background", "Background opacity"],
    ["Keys", "Translate", "Hide/show", "Open/stop"],
    ["Words", "Glossary profile", "Keep on this Deck", "List", "Rule", "Keep original"],
  ]) {
    await field.open(section);
    for (const label of labels)
      assert.ok(
        view.elements.some((n) => n.label === label || n.props.children === label),
        `${label} is not in ${section}`,
      );
  }
  await field.back();
  assert.equal(view.path, undefined, "the game is in front");
});

test("without a game the page only has the downloads", async (t) => {
  const { field, plugin, render, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await switchGame(null);
  await field.open("Model");
  assert.deepEqual(titles(view), ["Model"]);
  assert.ok(field("Other downloads"));
  assert.ok(!view.elements.some((n) => ["Translation", "Context"].includes(n.label)));
});

test("the main button opens the page at Model, wherever the page was", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  await field.choose("Context", "Qwen3 0.6B");
  await field.open("Words");
  await field.panel();
  assert.match(field("Go to Model")?.description ?? "", /Qwen3 0\.6B/);
  assert.equal(field("Start"), undefined, "one main button");
  field("Go to Model").onClick();
  await render();
  assert.equal(view.path, `${SETTINGS}/model`);
  assert.equal(view.visible, false);
  assert.equal(view.sections.find(({ open }) => open)?.title, "Model");
});

test("a page left open behind the panel follows the language chosen there", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Words");
  const rules = () => field("Rule").rgOptions.map((o) => o.data);
  assert.deepEqual(rules(), [""]);
  view.visible = true;
  await render();
  field("Translate to").onChange({ data: "fr" });
  await render();
  view.visible = false;
  await render();
  assert.deepEqual(rules(), ["", "Guild"], "the rules of a language are never saved in another");
});

for (const from of ["page", "panel"]) {
  test(`reloading in the ${from} keeps saved settings on the next change in the other view`, async (t) => {
    const { field, plugin, render, settings, view } = await ship(t);
    t.after(() => plugin.onDismount());
    await render();
    await field.open("Reading");
    field("Enhanced OCR").onChange(true);
    await render();
    await field.open("Look");
    field("Font").onChange({ data: "serif" });
    await render();
    Object.assign(settings, saved(view)[1]);

    // Only the newly mounted view fails to read the profile.
    view.fail = "profile";
    if (from === "page") {
      await field.panel();
      await field.open("Model");
    } else {
      view.mounted = false;
      await render();
      view.mounted = view.visible = true;
      await render();
    }
    view.fail = undefined;
    field("Reload saved profile").onClick();
    await render();
    view.visible = from === "page";
    await render();
    if (view.visible) field("Translate to").onChange({ data: "es" });
    else field("Background opacity").onChange(50);
    await render();
    const next = saved(view)[1];
    assert.equal(
      view.visible ? next.target : next.options.baseStyle.opacity,
      view.visible ? "es" : 50,
    );
    assert.equal(next.enhancedOCR, true);
    assert.equal(next.options.baseStyle.font, "serif");
  });
}

test("Settings brings a mounted page back in front of the game", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Words");
  view.visible = true;
  await render();
  DFL.Router.NavigateToRunningApp();
  field("Settings").onClick();
  await render();
  assert.equal(view.path, `${SETTINGS}/model`);
  assert.equal(view.visible, false);
  assert.equal(view.sections.find((s) => s.open)?.title, "Model");
});

test("every section opens, with an address of its own", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  const seen = new Set();
  for (const title of titles(view)) {
    view.sections.find((s) => s.title === title).select();
    await render();
    assert.deepEqual(
      view.sections.filter((s) => s.open).map((s) => s.title),
      [title],
    );
    seen.add(view.path);
  }
  assert.equal(seen.size, 5);
});

test("a panel left open by an update says so and offers nothing else", async (t) => {
  const { plugin, render, view } = await ship(t);
  await render();
  assert.ok(view.elements.some((n) => n.props.children === "Settings"));
  plugin.onDismount();
  await render();
  assert.match(words(view), /Go back and open it again/);
  assert.ok(!view.elements.some((n) => n.props.onClick || n.props.onChange));
});

test("the page says where to stop a session started in the panel", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Reading");
  view.visible = true;
  await render();
  field("Confirm offline play").onChange(true);
  await render();
  field("Start").onClick();
  await render();
  assert.ok(field("Stop"));
  view.visible = false;
  await render();
  assert.equal(
    view.elements.find((n) => n.props.role === "status")?.props.children,
    "Translation is running. Stop it in the panel to change settings.",
  );
  assert.equal(field("Enhanced OCR"), undefined);
});

test("an open page follows the game and saves nothing under another one", async (t) => {
  const { field, plugin, render, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Look");
  const late = field("Font").onChange;
  DFL.Router.MainRunningApp = { appid: 456, display_name: "B" };
  late({ data: "serif" });
  await render();
  assert.equal(view.profiles, undefined, "the game had already changed");
  await switchGame(456);
  field("Font").onChange({ data: "mono" });
  await render();
  const [id, { target, options }] = saved(view);
  assert.deepEqual([id, target, options.baseStyle.font], [456, "ja", "mono"]);
  await switchGame(null);
  assert.deepEqual(titles(view), ["Model"]);
  assert.ok(field("Other downloads"), "the section of the closed game leaves its place to Model");
});

test("a plugin that is reloaded with its page open leaves no route behind", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  await render();
  await field.open("Look");
  assert.ok(view.routes.has(SETTINGS));
  plugin.onDismount();
  assert.deepEqual([...view.routes.keys()], []);
});

test("a key is saved also when the page closes during the typing", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  await field.choose("Translation", "OpenAI");
  field("API key").onChange({ target: { value: "fake-key" } });
  await field.back();
  assert.equal(view.savedAccounts, undefined);
  t.mock.timers.tick(5000);
  await render();
  assert.deepEqual(view.savedAccounts, [["openai", "fake-key", ""]]);
});

test("a saved service that is not offered any more waits for another choice", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  view.options = { translation: { provider: "retired", model: "old", effort: "" } };
  await render();
  assert.ok(field("Go to Model"), "it cannot start");
  await field.open("Model");
  assert.ok(field.current("Translation"), "the row is not empty");
  await field.list("Translation");
  assert.ok(!field.choices().some(({ current }) => current));
  assert.equal(view.profiles, undefined, "nothing changes before the choice");
  await field
    .choices()
    .find(({ name }) => name === HY)
    .press();
  assert.equal(saved(view)[1].options.translation.provider, "local");
  assert.match(field.current("Translation"), /Hy-MT3 1\.8B/);
});

test("a download goes on when the page closes, and the panel shows it", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  await field.choose("Translation", "Qwen3 0.6B");
  field("Download and install").onClick();
  await render();
  assert.deepEqual(view.installs, ["qwen3"]);
  await field.back();
  catalog.progress = 0.4;
  await field.panel();
  assert.ok(field("Cancel · 40%"));
  assert.ok(!view.calls.includes("cancel_install"));
});

test("a panel download updates the open page through a single catalog poll", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  catalog.models["hy-mt3"].installed = false;
  await render();
  await field.open("Model");
  await field.list("Translation");
  view.visible = true;
  await render();
  field("Download Hy-MT3 1.8B").onClick();
  await render();
  const reads = () => view.calls.filter((name) => name === "catalog").length;
  const before = reads();
  catalog.progress = 0.4;
  t.mock.timers.tick(500);
  await render();
  assert.equal(reads(), before + 1);
  assert.ok(field("Cancel · 40%"));
  view.visible = false;
  await render();
  const hy = () => field.choices().find(({ name }) => name === HY).text;
  assert.match(hy(), /40%/);
  Object.assign(catalog, { busy: "", message: "Installation complete" });
  catalog.models["hy-mt3"].installed = true;
  t.mock.timers.tick(500);
  await render();
  assert.match(hy(), /\bInstalled\b/);
  assert.doesNotMatch(hy(), /40%/);
  await field.back();
  assert.ok(field("Verify"));
});

test("the panel reads the catalog again over the open page", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  Object.assign(catalog.models["hy-mt3"], { installed: false });
  const { free } = catalog;
  catalog.free = 1;
  await render();
  assert.ok(field("Download Hy-MT3 1.8B").disabled);
  await field.open("Model");
  catalog.free = free;
  view.visible = true;
  await render();
  assert.ok(!field("Download Hy-MT3 1.8B").disabled, "the space was freed meanwhile");
});

test("two views share one poll of a download, and none goes on when both close", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { catalog, field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  Object.assign(catalog, { busy: "qwen3", progress: 0.1 });
  const reads = async () => {
    const before = view.calls.length;
    for (let n = 0; n < 4; n++) {
      t.mock.timers.tick(500);
      await render();
    }
    return view.calls.slice(before).filter((name) => name === "catalog").length;
  };
  await render();
  await field.open("Model");
  view.visible = true;
  await render();
  assert.equal(await reads(), 4, "one reading for each tick");
  view.visible = false;
  await field.back();
  view.visible = false;
  await render();
  assert.equal(await reads(), 0, "nobody is looking");
});

test("without a game, Settings over the open page does not add it twice", async (t) => {
  const { field, plugin, render, switchGame, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await switchGame(undefined);
  await render();
  await field.open("Model");
  const { Navigate } = globalThis.DFL.Navigation;
  const pages = t.mock.method(globalThis.DFL.Navigation, "Navigate", Navigate);
  view.visible = true;
  await render();
  field("Settings").onClick();
  await render();
  assert.equal(pages.mock.callCount(), 0);
  assert.ok(view.path, "the page is still there");
});

test("the picture for the area is the one of the game, not of the page", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Reading");
  field("Choose area").onClick();
  for (let n = 0; n < 8 && view.path !== AREA; n++) {
    t.mock.timers.tick(250);
    await render();
  }
  assert.equal(view.path, AREA);
  assert.deepEqual(view.pictured, { path: undefined, visible: false });
});

const OFFLINE = [/\bOffline\b/];
const KEY = [/\bOnline\b/, /\bYour key\b/];
const ACCOUNT = [/\bOnline\b/, /\bYour account\b/];
const LOCAL = [
  [HY, "Built for translation and tested on a Steam Deck.", /\bInstalled\b/, /\bRecommended\b/],
  ["Qwen3 0.6B", "The smallest download that can follow the story.", /\b639 MB/],
  ["Qwen3 1.7B", "A larger Qwen3 that can follow the story.", /\b1\.8 GB/],
  ["Qwen3 4B", "The largest Qwen3 needs more memory.", /\b2\.5 GB/],
  [
    "Gemma 4 E2B",
    "This experimental model translates and follows the story in one request.",
    /\b3\.1 GB/,
  ],
].map((row) => [...row, ...OFFLINE]);
const GENERAL = "A general model that can follow the story.";
const PROGRAM = "Uses the program and the account you already have.";
const ONLINE = [
  ["Google Gemini", GENERAL, ...KEY],
  ["Anthropic Claude", GENERAL, ...KEY],
  ["OpenAI", GENERAL, ...KEY],
  ["OpenAI-compatible", "Your own server, such as Ollama.", /\bOnline\b/],
];
const PROGRAMS = [
  ["Codex CLI · OpenAI", PROGRAM, ...ACCOUNT],
  ["Claude Code CLI · Anthropic", PROGRAM, ...ACCOUNT],
];
const named = (choice, name) => choice.name === name || choice.name.startsWith(`${name} ·`);
function assertChoices(choices, expected) {
  for (const [name, sentence, ...labels] of expected) {
    const choice = choices.find((c) => named(c, name));
    assert.ok(choice, `${name} is not in the list`);
    assert.ok(choice.text.includes(sentence), `${name}: “${choice.text}”`);
    for (const label of labels) assert.match(choice.text, label, name);
  }
  assert.equal(choices.length, expected.length, choices.map(({ name }) => name).join());
}
/** The names between a heading and the next one. */
function under(field, heading, headings) {
  const listed = field.listed();
  const from = listed.indexOf(heading);
  assert.ok(from >= 0, `no heading “${heading}”`);
  const next = headings.map((h) => listed.indexOf(h)).filter((at) => at > from);
  const part = listed.slice(from, Math.min(...next, listed.length));
  return field
    .choices()
    .filter(({ name }) => part.includes(name))
    .map(({ name }) => name);
}

test("the choices for the translation are explained, in one list with its headings", async (t) => {
  const { catalog, field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  everyModel(catalog);
  await render();
  await field.open("Model");
  assert.match(field.current("Translation"), /Hy-MT3 1\.8B/);
  await field.list("Translation");
  const choices = field.choices();
  assertChoices(choices, [
    ...LOCAL,
    [
      FREE_GOOGLE,
      "This unofficial service needs no key or account and may refuse requests or stop.",
      /\bOnline\b/,
      /\bFree\b/,
    ],
    ["Google Translate · Cloud API", "Google Cloud Translation charges by character.", ...KEY],
    ...ONLINE,
    ...PROGRAMS,
  ]);
  const only = (label) => choices.filter(({ text }) => label.test(text)).map(({ name }) => name);
  assert.deepEqual(only(/\bRecommended\b/), [HY]);
  assert.deepEqual(
    only(/Translates/),
    choices.map((c) => c.name),
  );
  assert.deepEqual(
    only(/Follows the story/),
    choices
      .filter((c) => c.name !== HY && !c.name.startsWith("Google Translate"))
      .map((c) => c.name),
  );
  assert.deepEqual(only(/\bInstalled\b/), [HY]);
  assert.deepEqual(only(/\bFree\b/), [FREE_GOOGLE]);
  assert.deepEqual(
    choices.filter(({ current }) => current).map(({ name }) => name),
    [HY],
  );
  const headings = [
    "On this Deck",
    "Online, free",
    "Online, with your key",
    "Online, with your account",
  ];
  assert.deepEqual(
    field.listed().filter((text) => headings.includes(text)),
    headings,
  );
  assert.deepEqual(
    headings.map((heading) => under(field, heading, headings).length),
    [LOCAL.length, 1, ONLINE.length + 1, PROGRAMS.length],
  );
});

test("only confirmed missing keys and addresses are labelled in the list", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  view.accounts = { gemini: { token: "saved", base: "" } };
  await render();
  await field.open("Model");
  await field.list("Translation");
  const labelled = (label) =>
    field
      .choices()
      .filter((o) => o.text.includes(label))
      .map((o) => o.name);
  assert.deepEqual(labelled("Key missing"), [
    "Google Translate · Cloud API",
    "Anthropic Claude",
    "OpenAI",
  ]);
  assert.deepEqual(labelled("Address missing"), ["OpenAI-compatible"]);
  assert.ok(field.listed().includes("Key missing"));
  assert.ok(field.listed().includes("Address missing"));
});

test("unreadable accounts do not imply missing keys or addresses", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  view.fail = "accounts";
  await render();
  await field.open("Model");
  await field.list("Translation");
  assert.doesNotMatch(field.listed().join(" "), /Key missing|Address missing/);
});

test("focus enters the selected option and returns to its row on B or a choice", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  await field.choose("Translation", "Qwen3 0.6B");
  for (const role of ["Translation", "Context"]) {
    await field.list(role);
    const selected = view.elements.find((n) => n.props["aria-selected"]);
    assert.equal(view.focusPath, selected.path);
    if (role === "Translation") await field.back();
    else
      await field
        .choices()
        .find((o) => o.name === "OpenAI")
        .press();
    const row = view.elements.find((n) => n.label === role);
    assert.ok(view.focusPath.startsWith(`${row.path}/`));
    assert.ok(view.elements.find((n) => n.path === view.focusPath).props.onClick);
  }
});

test("the list for the context leaves out what cannot follow the story", async (t) => {
  const { catalog, field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  everyModel(catalog);
  await render();
  await field.open("Model");
  const off = ["Off", "Dialogue is translated without notes."];
  const joint = ["Combine with translation", "The translation model also follows the story."];
  const readers = [...LOCAL.slice(1), ...ONLINE, ...PROGRAMS];
  await field.list("Context");
  assertChoices(field.choices(), [off, ...readers]);
  assert.ok(!field.choices().some(({ text }) => /\bRecommended\b/.test(text)));
  assert.equal(field.choices().find(({ current }) => current)?.name, "Off");
  await field.back();
  await field.choose("Translation", "Qwen3 0.6B");
  await field.list("Context");
  assertChoices(field.choices(), [off, joint, ...readers]);
});

test("B or a choice goes back to the two rows, and a profile keeps its format", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  const effort = { provider: "codex", model: "gpt-6-luna", effort: "high" };
  view.options = { translation: effort };
  await render();
  await field.open("Model");
  const rows = () =>
    ["Translation", "Context"].filter((r) => view.elements.some((n) => n.label === r));
  await field.list("Translation");
  assert.deepEqual(rows(), [], "the list takes the place of the rows");
  await field.back();
  assert.equal(view.path, `${SETTINGS}/model`, "B closes the list and not the page");
  assert.deepEqual([field.choices(), rows()], [[], ["Translation", "Context"]]);
  await field.choose("Translation", "Codex CLI · OpenAI");
  assert.deepEqual(rows(), ["Translation", "Context"]);
  assert.equal(view.profiles, undefined, "the same choice keeps its model and its effort");

  for (const [name, provider, model] of [
    [FREE_GOOGLE, "google-free", "nmt"],
    ["Codex CLI · OpenAI", "codex", "gpt-6.3-astra"],
    ["Qwen3 0.6B", "local", "qwen3"],
  ]) {
    await field.choose("Translation", name);
    assert.deepEqual(rows(), ["Translation", "Context"]);
    assert.ok(field.current("Translation").includes(name));
    assert.deepEqual(saved(view)[1].options.translation, { provider, model, effort: "" });
  }
  assert.equal(saved(view)[1].model, "qwen3");
});

test("a change made in the page takes back the permission given in the panel", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  await field.choose("Translation", FREE_GOOGLE);
  await field.panel();
  field(SHARING).onChange(true);
  await render();
  assert.equal(field(SHARING).checked, true);
  await field.open("Reading");
  field("Enhanced OCR").onChange(true);
  await render();
  await field.panel();
  assert.equal(field(SHARING).checked, false);
  assert.equal(saved(view)[1].enhancedOCR, true);
});

test("the opacity of the background is a slider with steps of 10", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Look");
  const slider = view.elements.find((n) => n.label === "Background opacity");
  assert.equal(slider?.type, "SliderField");
  const { min, max, step, value } = slider.props;
  assert.deepEqual([min, max, step, value], [0, 100, 10, 100]);
  slider.props.onChange(40);
  await render();
  assert.equal(saved(view)[1].options.baseStyle.opacity, 40);
  assert.equal(field("Background opacity").value, 40);
});

test("B goes back to the game, also after the sections and a second visit", async (t) => {
  const { field, plugin, render, view } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  for (const title of ["Look", "Words"]) {
    await field.open(title);
    await field.back();
    assert.equal(view.path, undefined, `the game after ${title}`);
  }
  assert.deepEqual(view.stack.filter(Boolean), [], "no page of Ludoglot is left behind the game");
});

test("the three modes share a selection and only automatic reading has a pace", async (t) => {
  const { field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  assert.equal(field("Pace"), undefined);
  for (const label of ["Manual", "On input", "Automatic"]) {
    field(label).onClick();
    await render();
    assert.equal(field(label)["aria-pressed"], true);
    await field.open("Reading");
    assert.equal(field(label)["aria-pressed"], true);
    assert.equal(!!field("Pace"), label === "Automatic");
    field("Manual").onClick();
    await render();
    await field.panel();
    assert.equal(field("Manual")["aria-pressed"], true);
  }
});
test("model status is explicit and other downloads start closed", async (t) => {
  const { field, plugin, render } = await ship(t);
  t.after(() => plugin.onDismount());
  await render();
  await field.open("Model");
  assert.match(field.current("Translation"), /Ready/);
  assert.match(field.current("Context"), /Off/);
  assert.equal(field("Download model"), undefined);
  field("Other downloads").onClick();
  await render();
  assert.ok(field("Download model"));
  await field.choose("Translation", "Qwen3 0.6B");
  assert.match(field.current("Translation"), /Not installed/);
  await field.choose("Translation", "OpenAI");
  assert.match(field.current("Translation"), /Key missing/);
});
