import SwiftUI

extension Check {
  @MainActor static func checkModes() async throws {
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
        WindowOCR.scan(source, band: "whole", picture: false, timeout: 30, accurate: true)?.text.lowercased() ?? ""
      }.value
    }
    let simple = try await labels()
    precondition(
      simple.contains("modes") && !simple.contains("analysis and timing"), "mode navigation")
    precondition(!simple.contains("narrative analysis") && !simple.contains("style options"))
    state.translation.model = "gemma4-e2b"
    state.linked = true
    let linked = try await labels()
    precondition(
      linked.contains("narrative analysis") && linked.contains("style options"),
      "the single model still has narrative and visual options")
    state.linked = false
    state.active = true
    state.regions = [["kind": "dialogue", "font": "sans", "align": "left"]]
    let reused = try await labels()
    precondition(
      reused.contains("edit styles") && !reused.contains("analyze screen"),
      "local corrections remain available without analysis")
    state.active = false
    engine.profile["styles"] = ["sample": state.regions]
    state.mode = "manual"
    state.profileName = "Sample"
    try await expect("layout", within: 3) { !state.library.isEmpty }
    let saved = try await labels()
    precondition(saved.contains("saved styles") && saved.contains("reuse saved styles"), saved)
    engine.profile = ["rules": [String: String](), "stylesUnavailable": true]
    state.target = "fr"
    try await expect("unavailable styles", within: 3) { state.stylesUnavailable }
    let unavailable = try await labels()
    precondition(unavailable.contains("cannot read saved styles") && !unavailable.contains("reuse saved styles"), unavailable)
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
    state.translation.model = "gemma4-e2b"
    state.linked = true
    engine.profile["rules"] = ["Gate": "Porte"]
    state.target = "fr"
    try await expect("new glossary", within: 3) { state.terms.first?.target == "Porte" }
    precondition(state.linked && state.translation.model == "gemma4-e2b")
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
    state.graphics.provider = "local"
    precondition(state.timingRows.map(\.key) == always + ["analysis", "graphics"])
    state.extras.story = []
    precondition(state.timingRows.map(\.key) == always + ["graphics"])
    state.extras.story = ["characters"]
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
    precondition(state.timingRows.map(\.key) == always + ["graphics"])
    state.preset("eco")
    precondition(state.activePreset == "eco")
  }
}
