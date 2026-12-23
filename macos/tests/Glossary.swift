import SwiftUI

extension Check {
  @MainActor static func checkGlossary() async throws {
    let engine = ScriptedEngine()
    engine.profile = [
      "rules": ["Avery": "Avery", "Gate": "Porta", "Vale": "Valle", "Wolf": "Lupo"],
      "automatic": ["Gate", "Vale", "Wolf"],
    ]
    let state = MacState(engine: engine)
    state.duplicate = { false }
    state.windows = [
      GameWindow(
        id: 1, pid: getpid(), owner: "Fixture", title: "Test", frame: .zero,
        bundle: "com.valvesoftware.steam.620")
    ]
    state.selected = 1
    try await expect("glossary", within: 3) { state.terms.count == 4 }
    let stable = state.terms[0].id
    state.terms[1].target = "Cancello"
    engine.saved = ["ok": false]
    state.saveTerms()
    let payload = engine.sent.last!.data
    precondition(
      payload["automatic"] as? [String] == ["Vale", "Wolf"],
      "editing one entry must preserve the origin of the others")
    try await expect("save failure", within: 3) { state.status.contains("Check") }
    precondition(state.terms[1].target == "Cancello", "failed saves preserve the draft")
    engine.saved = payload
    state.saveTerms()
    try await expect("save", within: 3) { state.status.contains("saved") }
    precondition(state.terms[0].id == stable, "untouched rows keep their identity after save")
    state.suggestions = ["Vale": "Valle", "Lake": "Lago"]
    let panel = NSWindow(
      contentRect: NSRect(x: 0, y: 0, width: 800, height: 660),
      styleMask: [.titled], backing: .buffered, defer: false)
    panel.contentView = NSHostingView(rootView: SettingsView(state: state, pane: .glossary))
    panel.center()
    panel.orderFrontRegardless()
    defer { panel.orderOut(nil) }
    try await pause(0.45)
    let source = GameWindow(
      id: CGWindowID(panel.windowNumber), pid: getpid(),
      owner: "Fixture", title: "Test", frame: panel.frame, bundle: "Test")
    let text = await Task.detached {
      WindowOCR.scan(source, band: "whole", picture: false, timeout: 30, accurate: true)?.text.lowercased() ?? ""
    }.value
    precondition(
      text.contains("my rules") && text.contains("by the model") && text.contains("suggestions"))
    precondition(state.proposals == ["Lake": "Lago"])
    precondition(!state.terms[1].automatic && state.terms[2].automatic)
    state.terms[2].automatic = false
    engine.saved = ["rules": payload["rules"]!, "automatic": ["Wolf"]]
    state.saveTerms()
    precondition(engine.sent.last?.data["automatic"] as? [String] == ["Wolf"])
    try await expect("confirmation", within: 3) { !state.editingLocked }
    precondition(state.terms.filter(\.automatic).map(\.source) == ["Wolf"])
    state.terms.removeLast()
    state.terms[1].source = "Door"
    state.saveTerms()
    precondition(
      engine.sent.last?.data["rules"] as? [String: String] == [
        "Avery": "Avery", "Door": "Cancello", "Vale": "Valle",
      ])
    state.target = "de"
    try await expect("reload", within: 3) { !state.editingLocked }
    precondition(state.terms.filter(\.automatic).map(\.source) == ["Gate", "Vale", "Wolf"])
    try await checkGlossaryStop()
    try await checkGlossaryRepair()
  }

  @MainActor static func fixtureProfile() async throws -> (MacState, ScriptedEngine) {
    let engine = ScriptedEngine()
    let state = MacState(engine: engine)
    state.duplicate = { false }
    state.windows = [
      GameWindow(
        id: 1, pid: getpid(), owner: "Fixture", title: "Test", frame: .zero,
        bundle: "com.valvesoftware.steam.620")
    ]
    state.selected = 1
    try await expect("profile", within: 3) { !state.editingLocked }
    return (state, engine)
  }

  @MainActor static func checkGlossaryStop() async throws {
    let (state, engine) = try await fixtureProfile()
    setShortcuts(state)
    state.terms = [Term(source: "Lake", target: "Lago")]
    state.permission = true
    state.models = [MacModel(id: "hy-mt3", name: "Test", size: 1, installed: true, present: true)]
    state.offline = true
    engine.starting = ["ok": false]
    state.start()
    precondition(engine.count("start") == 1)
    try await expect("rejected start", within: 3) { !state.editingLocked }
    precondition(state.terms.first?.source == "Lake", "a rejected start must preserve the draft")
    state.active = true
    state.stop()
    try await expect("normal stop", within: 3) { !state.editingLocked }
    precondition(
      state.terms.first?.source == "Lake", "stopping an unchanged session preserves the draft")
    engine.stopped = ["rules": ["Hill": "Collina"], "automatic": ["Hill"]]
    state.active = true
    state.stop()
    try await expect("clean stop", within: 3) { !state.editingLocked }
    precondition(
      state.terms.count == 1 && state.terms[0].source == "Hill" && state.terms[0].automatic)
    engine.stopped = [:]
    engine.profile = ["rules": ["Crypt": "Cripta"], "automatic": ["Crypt"]]
    state.active = true
    state.stop()
    try await expect("service stopped", within: 3) { !state.editingLocked }
    precondition(
      state.terms.map(\.source) == ["Crypt"], "reload terms even when the service stopped first")
    engine.saved = engine.profile
    state.saveTerms()
    precondition(engine.sent.last?.data["automatic"] as? [String] == ["Crypt"])
    try await expect("resave", within: 3) { !state.editingLocked }
    let count = engine.count("save")
    engine.profile = ["ok": false]
    state.active = true
    state.stop("Service stopped.")
    try await expect("disk unavailable", within: 3) { state.status.contains("Cannot read") }
    state.saveTerms()
    precondition(engine.count("save") == count, "cannot save stale glossary after a failed reload")
  }

  @MainActor static func checkGlossaryRepair() async throws {
    let (state, engine) = try await fixtureProfile()
    let count = engine.count("save")
    engine.profile = ["ok": false]
    state.target = "de"
    try await pause(0.1)
    precondition(
      state.terms.isEmpty && !state.editingLocked, "allow manual repair after a failed initial read"
    )
    state.terms = [Term(source: "Lake", target: "See")]
    state.saveTerms()
    precondition(engine.count("save") == count && state.glossaryAccess == .repair)
    engine.saved = ["rules": ["Lake": "See"]]
    engine.profile = engine.saved
    state.saveTerms(replace: true)
    try await expect("deliberate replacement", within: 3) { state.glossaryAccess == .ready && !state.editingLocked }
    precondition(engine.count("save") == count + 1 && state.terms.first?.target == "See")
    engine.stopped = ["rules": ["Hill": "Collina"], "automatic": ["Hill"]]
    state.stop()
    engine.profile = ["rules": ["Sky": "Ciel"]]
    state.target = "fr"
    try await expect("other language", within: 3) { state.terms.first?.source == "Sky" }
    precondition(state.suggestions.isEmpty)
    engine.saved = ["ok": false]
    state.saveTerms()
    state.target = "it"
    try await expect("late save", within: 3) { !state.editingLocked }
    precondition(state.status.contains("previous"))
    state.stop()
    state.mode = "none"
    try await pause(0.1)
    precondition(state.terms.isEmpty, "a late stop cannot repopulate another profile")
  }
}
