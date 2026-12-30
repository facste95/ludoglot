import SwiftUI

extension Check {
  /// Even the largest choice must fit without silently shrinking the preview.
  @MainActor static func checkStylePreview() {
    let base = TranslationCanvas.natural(line: StyleSample.line, em: nil)
    for font in ["sans", "serif", "mono", "legible"] {
      let fit = TranslationCanvas.fit(
        "Sample text", wanted: base, width: 440, height: StyleSample.height,
        room: StyleSample.height, rows: 1, factor: 2,
        font: { TranslationCanvas.font(["font": font], $0) })
      precondition(fit.size == base * 2, "200% preview shrank for \(font) to \(fit.size)")
    }
  }

  @MainActor static func checkModes() async throws {
    checkStylePreview()
    let engine = ScriptedEngine()
    let state = MacState(engine: engine)
    state.models = ["hy-mt3", "qwen3", "gemma4-e2b"].map {
      MacModel(id: $0, name: $0, size: 1, installed: true, present: true)
    }
    let panel = NSWindow(
      contentRect: NSRect(x: 0, y: 0, width: 840, height: 800),
      styleMask: [.titled], backing: .buffered, defer: false)
    panel.contentView = NSHostingView(rootView: SettingsView(state: state, pane: .modes))
    panel.center()
    panel.orderFrontRegardless()
    defer { panel.orderOut(nil) }
    func labels() async throws -> String {
      try await pause(0.35)
      let source = GameWindow(
        id: CGWindowID(panel.windowNumber), pid: getpid(),
        owner: "Fixture", title: "Test", frame: panel.frame, bundle: "Test")
      return await Task.detached {
        WindowOCR.scan(source, band: "whole", timeout: 30, accurate: true)?.text.lowercased() ?? ""
      }.value
    }
    let simple = try await labels()
    precondition(
      simple.contains("modes") && !simple.contains("analysis and timing"), "mode navigation")
    precondition(!simple.contains("remember the dialogue"))
    precondition(simple.contains("context") && !simple.contains("deep analysis"), simple)
    state.translation.model = "gemma4-e2b"
    state.linked = true
    state.manual = true
    let linked = try await labels()
    precondition(
      linked.contains("remember the dialogue") && linked.contains("suggest names"),
      "the single model still has the options of the context")
  }

  @MainActor static func checkModeLanguage() async throws {
    let engine = ScriptedEngine()
    engine.profile = [
      "rules": ["Gate": "Porta"],
      "options": [
        "translation": ["provider": "local", "model": "qwen3"]
      ],
    ]
    let state = MacState(engine: engine)
    state.mode = "manual"
    state.profileName = "Fixture"
    try await expect("saved model", within: 3) { state.translation.model == "qwen3" }
    state.extras.baseStyle = BaseStyle(["color": "#fedcba", "background": "#123456", "opacity": 64, "font": "serif", "size": 24])
    let custom = state.extras.baseStyle
    state.translation.model = "gemma4-e2b"
    state.linked = true
    engine.profile["rules"] = ["Gate": "Porte"]
    state.target = "fr"
    try await expect("new glossary", within: 3) { state.terms.first?.target == "Porte" }
    precondition(state.linked && state.translation.model == "gemma4-e2b")
    precondition(state.extras.baseStyle == custom)
    state.profileName = "Different"
    try await expect("new profile uses automatic style", within: 3) {
      !state.editingLocked && state.extras.baseStyle == BaseStyle()
    }
    state.profileName = "Fixture"
    try await expect("restored style", within: 3) {
      !state.editingLocked && state.extras.baseStyle == custom
    }
  }

  @MainActor static func checkModeTiming() {
    let state = MacState(engine: ScriptedEngine())
    state.manual = true
    let always = ["ocr", "translation"]
    precondition(state.timingRows.map(\.key) == always)
    precondition(state.timingRows.first?.showInterval == false)
    state.preset("fast")
    precondition(state.activePreset == "fast", "manual OCR retains the fast preset")
    state.preset("balanced")
    state.manual = false
    precondition(state.timingRows.first?.showInterval == true)
    state.analysis.provider = "local"
    precondition(state.checksDialogue, "Hy-MT3 needs the second step")
    precondition(state.timingRows.map(\.key) == always + ["analysis"])
    state.translation.model = "qwen3"
    precondition(!state.checksDialogue)
    state.extras.story = []
    precondition(state.timingRows.map(\.key) == always)
    state.extras.story = ["context"]
    state.extras.timing["analysis"] = [5000, 60]
    precondition(state.activePreset == nil)
    state.analysis.provider = "off"
    precondition(state.activePreset == "balanced")
    state.analysis.provider = "local"
    precondition(state.activePreset == nil && state.extras.timing["analysis"] == [5000, 60])
    state.analysis.provider = "off"
    state.translation.provider = "gemini"
    precondition(
      state.extras.timing["translation"] == [1000, 90],
      "hidden timing must not change provider defaults")
    state.linked = true
    precondition(state.timingRows.map(\.key) == always)
    state.preset("eco")
    precondition(state.activePreset == "eco")
  }

  /// One choice covers manual reading, the automatic presets and edited times.
  @MainActor static func checkReadingChoice() {
    let state = MacState(engine: ScriptedEngine())
    precondition(state.reading == "balanced" && !state.manual)
    for name in ["fast", "eco", "balanced"] {
      state.offline = true
      state.reading = name
      precondition(state.reading == name && !state.manual, name)
      precondition(state.extras.timing == Extras.pace(name, remote: false), name)
      precondition(!state.offline, "a new pace changes request frequency and resets consent")
    }
    state.offline = true
    state.reading = "manual"
    precondition(state.manual && !state.offline, "manual reading needs a new confirmation")
    precondition(state.activePreset == "balanced")
    precondition(state.timingRows.first?.showInterval == false)

    // A timeout edited in manual mode survives the return to automatic reading.
    state.extras.timing["ocr"] = [350, 20]
    precondition(state.reading == "manual" && state.activePreset == nil)
    state.reading = "custom"
    precondition(!state.manual && state.reading == "custom")
    precondition(state.extras.timing["ocr"] == [350, 20])

    // So does an interval that manual mode does not show.
    state.extras.timing["ocr"] = [500, 8]
    state.reading = "manual"
    precondition(state.activePreset == nil && state.extras.timing["ocr"] == [500, 8])
    state.reading = "fast"
    precondition(!state.manual && state.reading == "fast")
    precondition(state.extras.timing["ocr"] == [150, 8])

    // Times saved by earlier versions are still recognized.
    state.extras.restore(["timing": Extras.pace("eco", remote: false)])
    precondition(state.reading == "eco")
    state.extras.restore(["timing": ["ocr": [700, 8]]])
    precondition(state.reading == "custom")
  }
}
