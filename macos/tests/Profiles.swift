import SwiftUI

extension Check {
  @MainActor static func checkProfiles() async throws {
    try await checkReadingProfile()
    try await checkInitialRepair()
    try await checkLanguageRepair()
  }

  /// Each profile remembers how its game is read, not only how it is translated.
  @MainActor private static func checkReadingProfile() async throws {
    let (state, engine) = try await fixtureProfile()
    let area = [0.5, 0.25, 0.25, 0.5]
    engine.profile = [
      "rules": ["Lake": "Lac"],
      "options": [
        "deep": true, "layout": ["provider": "claude-code", "model": "sonnet"],
        "analysis": ["provider": "claude-code", "model": "opus"],
        "reading": ["manual": true, "accurate": true, "key": "y", "area": area] as Message,
      ] as Message,
    ]
    state.mode = "manual"
    state.profileName = "Second"
    try await expect("saved reading", within: 3) { !state.editingLocked && state.manual }
    precondition(state.manual && state.accurateOCR && state.shortcuts[.translate].key == .y)
    precondition(state.band == "custom" && state.area.fractions == area)
    precondition(state.analysis.model == "opus" && !state.consent)
    engine.profile = ["rules": [String: String]()]
    state.accurateOCR = false
    state.profileName = "New"
    try await expect("new profile", within: 3) { !state.editingLocked }
    state.accurateOCR = true
    state.profileName = "Second"
    try await expect("draft of the first", within: 3) { !state.editingLocked }
    precondition(!state.accurateOCR && state.analysis.model == "opus", "restore only this profile's draft")
  }

  @MainActor private static func checkInitialRepair() async throws {
    let (state, engine) = try await fixtureProfile()
    state.mode = "none"
    engine.profile = ["ok": false]
    state.profileName = "Repair"
    state.mode = "manual"
    try await expect("broken terms", within: 3) { state.glossaryAccess == .repair }
    state.terms = [Term(source: "Lake", target: "Lac")]
    engine.saved = ["rules": ["Lake": "Lac"]]
    engine.profile = [
      "rules": ["Lake": "Lac"], "options": ["story": ["suggest"]],
    ]
    state.saveTerms(replace: true)
    try await expect("repair", within: 3) { !state.editingLocked }
    precondition(state.extras.story == ["suggest"])
    precondition(state.terms.first?.target == "Lac")
  }

  @MainActor private static func checkLanguageRepair() async throws {
    let (state, engine) = try await fixtureProfile()
    let saved: Message = [
      "rules": ["Lake": "Lac"],
      "options": ["analysis": ["provider": "gemini"], "story": ["suggest"]],
    ]
    state.extras.story = ["context"]
    state.translation.provider = "openai"
    try await expect("keys", within: 2) { state.accounts.access == .ready }
    state.accounts["openai"].token = "fixture"
    for repair in [false, true] {
      engine.profile = ["ok": false]
      state.target = repair ? "es" : "de"
      try await expect("broken language", within: 3) { state.glossaryAccess == .repair }
      engine.profile = saved
      if repair {
        state.terms = [Term(source: "Lake", target: "Lago")]
        state.saveTerms(replace: true)
      } else {
        state.target = "fr"
      }
      try await expect("language read", within: 3) {
        !state.editingLocked && state.glossaryAccess == .ready
      }
      precondition(state.extras.story == ["context"] && state.analysis.provider == "off")
      precondition(state.translation.provider == "openai" && state.translation.token == "fixture")
    }
  }
}
