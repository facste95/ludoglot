import assert from "node:assert/strict";
import { test } from "node:test";
import { canSend, localModel, needsConsent } from "../src/ai.ts";

const choice = (provider, model = "", connection = {}) => ({
  provider,
  model,
  token: "",
  base: "",
  ...connection,
});
const local = (model) => choice("local", model);
const session = (translation, analysis, consent) => ({ translation, analysis, consent });

const OFF = choice("off");
const LOCAL = local("qwen3");
const CLOUD = ["gemini", "claude", "openai"].map((provider) =>
  choice(provider, `${provider}-test-model`, { token: "synthetic-key" }),
);
const COMPATIBLE = choice("compatible", "vendor/test-model", {
  base: "http://192.168.1.20:11434/v1",
});
const REMOTE = [...CLOUD, COMPATIBLE];

// The same choice as the only remote role, first for translation and then for analysis.
const inEachRole = (remote, consent) => [
  session(remote, OFF, consent),
  session(LOCAL, remote, consent),
];
const assertCanSend = (ai, expected) => assert.equal(canSend(ai), expected, JSON.stringify(ai));

test("local roles need the one managed model they use", () => {
  const cases = [
    [local("hy-mt3"), OFF, "hy-mt3"],
    [local("hy-mt3"), CLOUD[0], "hy-mt3"],
    [CLOUD[0], local("gemma4-e2b"), "gemma4-e2b"],
    [local("qwen3"), local("qwen3"), "qwen3"],
    [local("gemma4-e2b"), local("gemma4-e2b"), "gemma4-e2b"],
  ];
  for (const [translation, analysis, expected] of cases) {
    const ai = session(translation, analysis, true);
    assert.equal(localModel(ai), expected, JSON.stringify(ai));
  }
});

test("only the OCR is installed when no role is local", () => {
  for (const remote of REMOTE) {
    assert.equal(localModel(session(remote, OFF, true)), "ocr-only", remote.provider);
    assert.equal(localModel(session(CLOUD[0], remote, true)), "ocr-only", remote.provider);
  }
});

test("two local models or an analysis with Hy-MT3 are refused", () => {
  const conflicts = [
    [local("qwen3"), local("gemma4-e2b")],
    [local("hy-mt3"), local("qwen3")],
    [local("hy-mt3"), local("hy-mt3")],
    [CLOUD[0], local("hy-mt3")],
  ];
  for (const [translation, analysis] of conflicts) {
    const ai = session(translation, analysis, true);
    assert.throws(() => localModel(ai), Error, JSON.stringify(ai));
    assertCanSend(ai, false);
  }
});

test("consent is needed as soon as one role is remote", () => {
  assert.equal(needsConsent(session(LOCAL, OFF, false)), false);
  assert.equal(needsConsent(session(LOCAL, LOCAL, false)), false);
  for (const remote of REMOTE) {
    for (const ai of inEachRole(remote, false)) {
      assert.equal(needsConsent(ai), true, JSON.stringify(ai));
    }
  }
});

test("a local session can start without consent, keys or an analysis model", () => {
  assertCanSend(session(LOCAL, OFF, false), true);
  assertCanSend(session(LOCAL, LOCAL, false), true);
});

test("a remote role can send only after an explicit consent", () => {
  for (const remote of REMOTE) {
    for (const ai of inEachRole(remote, true)) assertCanSend(ai, true);
    for (const consent of [false, undefined, "true", 1]) {
      for (const ai of inEachRole(remote, consent)) assertCanSend(ai, false);
    }
  }
});

test("translation and analysis can use different providers or models", () => {
  const [gemini, claude] = CLOUD;
  assertCanSend(session(gemini, claude, true), true);
  assertCanSend(session(gemini, { ...gemini, model: "gemini-other-model" }, true), true);
});

test("a cloud provider needs its own key in each role", () => {
  for (const cloud of CLOUD) {
    for (const token of ["", "  "]) {
      const keyless = { ...cloud, token };
      assertCanSend(session(keyless, cloud, true), false);
      assertCanSend(session(cloud, keyless, true), false);
    }
  }
});

test("every active role needs a model", () => {
  for (const active of [LOCAL, ...REMOTE]) {
    for (const model of ["", "  "]) {
      for (const ai of inEachRole({ ...active, model }, true)) assertCanSend(ai, false);
    }
  }
});

test("an unexpected provider is refused and translation cannot be off", () => {
  for (const provider of ["", "unknown"]) {
    const unexpected = choice(provider, "test-model", { token: "synthetic-key" });
    for (const ai of inEachRole(unexpected, true)) assertCanSend(ai, false);
  }
  assertCanSend(session(OFF, OFF, true), false);
});

test("a compatible server needs a safe explicit address", () => {
  const cases = [
    ["https://ai.example.com/v1", "", true],
    ["https://ai.example.com/v1", "synthetic-key", true],
    ["http://localhost:11434/v1", "", true],
    ["http://127.0.0.1:11434/v1", "", true],
    ["http://10.0.0.5:11434/v1", "", true],
    ["http://10.0.0.5:11434/v1", "synthetic-key", false],
    ["http://ai.example.com/v1", "", false],
    ["http://10.0.0.5.example.com/v1", "", false],
    ["https://169.254.169.254/v1", "", false],
    ["https://user:secret@ai.example.com/v1", "", false],
    ["https://ai.example.com/v1?key=synthetic-key", "", false],
    ["https://ai.example.com", "", false],
    ["http://[fd00::5]:11434/v1", "", true],
    ["http://[::1]:11434/v1", "", true],
    ["https://[fe80::1]/v1", "", false],
    ["https://[::ffff:169.254.169.254]/v1", "", false],
    ["https://a.example/x/../v1", "", false],
    ["https://a.example/v1?", "", false],
    ["https://a.example/v1#", "", false],
    ["http://[fd::1]/v1", "", false],
    ["http://10.1/v1", "", false],
    ["https://[fd00:ec2::254]/v1", "", false],
    ["https://[::a9fe:a9fe]/v1", "", false],
    ["https://[64:ff9b::a9fe:a9fe]/v1", "", false],
    ["ftp://ai.example.com/v1", "", false],
    ["not an address", "", false],
    ["", "", false],
  ];
  for (const [base, token, expected] of cases) {
    for (const ai of inEachRole({ ...COMPATIBLE, base, token }, true)) assertCanSend(ai, expected);
  }
});
test("deep analysis needs a model and its own permission for images", () => {
  const ai = {
    translation: LOCAL,
    analysis: choice("joint"),
    layout: choice("codex", "gpt-6.3-astra"),
    deep: true,
    consent: false,
  };
  assertCanSend(ai, false);
  assertCanSend({ ...ai, consent: true }, false);
  assertCanSend({ ...ai, imageConsent: true }, true);
  assertCanSend({ ...ai, deep: false }, true);
  for (const layout of [undefined, OFF, choice("codex"), local("qwen3")])
    assertCanSend({ ...ai, layout, imageConsent: true }, false);
  assertCanSend({ ...ai, layout: local("gemma4-e2b"), translation: LOCAL }, true);
  const cloud = { ...ai, imageConsent: true, translation: choice("claude-code", "sonnet") };
  assertCanSend(cloud, false);
  assertCanSend({ ...cloud, consent: true }, true);
});

import { changeProvider, PRESETS, pace } from "../src/ai.ts";

test("provider changes preserve user timings and switch only the preset translator", () => {
  for (const { data } of PRESETS) {
    const local = pace(data, true);
    const remote = changeProvider(local, false);
    assert.deepEqual(remote, pace(data, false));
    assert.deepEqual(changeProvider(remote, true), local);
  }
  const custom = { ...pace(500, true), translation: [123, 45] };
  assert.deepEqual(changeProvider(custom, false), custom);
});

test("Google Translate is text-only and requires a key and consent", () => {
  const google = choice("google", "nmt", { token: "synthetic" });
  const ai = session(google, OFF, true);
  assertCanSend(ai, true);
  assert.equal(localModel(ai), "ocr-only");
  assertCanSend({ ...ai, consent: false }, false);
  assertCanSend(session({ ...google, token: "" }, OFF, true), false);
  assertCanSend(session(google, choice("joint"), true), false);
  assertCanSend(session(LOCAL, google, true), false);
  assertCanSend({ ...ai, deep: true, imageConsent: true, layout: google }, false);
  assertCanSend({ ...ai, deep: true, imageConsent: true, layout: CLOUD[0] }, true);
});
