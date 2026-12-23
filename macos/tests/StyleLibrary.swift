import SwiftUI

extension Check {
  @MainActor static func checkStyleLibrary() async throws {
    checkStyleRange()
    try await checkStyleEdits()
    try await checkLiveStyles()
    try await checkRejectedLiveStyle()
    try await checkLateStyleReply()
    try await checkProfileVisuals()
    try await checkInitialRepair()
    try await checkLanguageRepair()
  }

  private static var menuStyle: Message {
    [
      "kind": "menu", "font": "sans", "align": "left", "size": 28.0,
      "box": [0.2, 0.1, 0.6, 0.2], "confidence": 0.24, "color": "#eeeeee",
      "background": "#111111",
    ]
  }
  private static var nameStyle: Message {
    var name = menuStyle
    name["kind"] = "name"
    name["confidence"] = 0.12
    return name
  }

  @MainActor private static func checkStyleEdits() async throws {
    let (state, engine) = try await fixtureProfile()
    let menu = menuStyle
    let name = nameStyle
    let original = [menu, name]
    precondition(["auto", "reuse", "font", "save"].allSatisfy(state.extras.visual.contains))
    engine.profile["styles"] = ["a": original, "b": [name]]
    state.target = "fr"
    try await expect("saved library", within: 3) { state.library.count == 2 }

    var draft = menu
    draft["font"] = "mono"
    draft["size"] = 32.0
    var edited = original
    edited[0] = draft
    edited[0]["confidence"] = 1.0
    engine.stylesReply = ["ok": false]
    state.updateStyle("a", previous: original, index: 0, style: draft)
    let change = engine.sent.last!
    precondition(
      change.command == "save_styles" && change.data["profile"] as? String == state.profile)
    precondition(NSArray(array: change.data["previous"] as! [Message]).isEqual(to: original))
    precondition(NSArray(array: change.data["regions"] as! [Message]).isEqual(to: edited))
    precondition(state.editingLocked)
    try await expect("failed write", within: 3) { !state.editingLocked }
    precondition(state.library["a"]?[0]["font"] as? String == "sans")
    engine.stylesReply = ["styles": ["a": edited, "b": [name]]]
    state.updateStyle("a", previous: original, index: 0, style: draft)
    try await expect("updated style", within: 3) {
      state.library["a"]?[0]["font"] as? String == "mono"
    }
    let writes = engine.count("save_styles")
    state.updateStyle("a", previous: original, index: 0, style: draft)
    precondition(engine.count("save_styles") == writes, "stale drafts must be rejected")
    engine.stylesReply = ["styles": ["a": [name], "b": [name]]]
    state.updateStyle("a", previous: edited, index: 0, style: nil)
    precondition(
      NSArray(array: engine.sent.last!.data["regions"] as! [Message]).isEqual(to: [name]))
    try await expect("one removed", within: 3) { state.library["a"]?.count == 1 }
    precondition(state.library["b"]?.count == 1)
  }

  @MainActor private static func checkLiveStyles() async throws {
    let (state, engine) = try await fixtureProfile()
    let menu = menuStyle
    let name = nameStyle
    state.active = true
    state.layout = "b"
    state.regions = [name]
    state.updateStyle("b", previous: [name], index: 0, style: menu)
    precondition(engine.sent.last?.command == "correct")
    precondition(
      NSArray(array: engine.sent.last!.data["previous"] as! [Message]).isEqual(to: [name]))
    engine.stopped = ["rules": ["Gate": "Porte"]]
    engine.profile["styles"] = ["b": [menu]]
    state.stop()
    try await expect("stop refreshes both", within: 3) { !state.editingLocked }
    precondition(state.terms.first?.target == "Porte" && state.library.count == 1)
  }

  @MainActor private static func checkRejectedLiveStyle() async throws {
    let (state, engine) = try await fixtureProfile()
    state.active = true
    state.layout = "a"
    state.regions = [nameStyle]
    engine.stylesReply = ["ok": false]
    state.updateStyle("a", previous: [nameStyle], index: 0, style: menuStyle)
    state.layout = "b"
    state.regions = [menuStyle]
    try await expect("live correction", within: 3) { !state.savingStyles }
    precondition(
      state.status.contains("Check the values"),
      "a rejected edit needs feedback after a layout change")
    precondition(NSArray(array: state.regions).isEqual(to: [menuStyle]))
  }

  @MainActor private static func checkLateStyleReply() async throws {
    let (state, engine) = try await fixtureProfile()
    let menu = menuStyle
    engine.profile["styles"] = ["b": [menu]]
    state.target = "fr"
    try await expect("first layout", within: 3) { state.library["b"] != nil }
    engine.stylesReply = ["ok": false]
    state.updateStyle("b", previous: [menu], index: 0, style: nil)
    state.mode = "none"
    try await pause(0.1)
    precondition(state.library.isEmpty && !state.extras.visual.contains("save"))
    precondition(state.status.contains("previous"), "report late failures")
    state.updateStyle("b", previous: [menu], index: 0, style: nil)
    precondition(engine.count("save_styles") == 1, "no writes for an anonymous session")
  }

  @MainActor private static func checkProfileVisuals() async throws {
    let (state, engine) = try await fixtureProfile()
    engine.profile = [
      "rules": ["Lake": "Lac"], "stylesUnavailable": true,
      "options": ["visual": ["types", "size"]],
    ]
    state.mode = "manual"
    state.profileName = "Second"
    try await expect("broken library", within: 3) { state.stylesUnavailable }
    precondition(state.terms.first?.target == "Lac" && state.library.isEmpty)
    precondition(state.extras.visual == ["types", "size"], "a saved opt-out must win")
    for profile in ["New", "Legacy"] {
      state.extras.visual = ["types"]
      engine.profile = ["rules": [String: String]()]
      if profile == "Legacy" { engine.profile["options"] = ["story": ["context"]] }
      state.profileName = profile
      try await expect("direct profile switch", within: 3) { !state.editingLocked }
      precondition(state.extras.visual == Extras().visual + ["save"], "isolated defaults")
    }
    state.profileName = "Second"
    try await expect("return to second", within: 3) { !state.editingLocked }
    precondition(state.extras.visual == ["types"], "restore only this profile's draft")
    state.mode = "none"
    state.extras.visual.removeAll { $0 == "auto" || $0 == "reuse" }
    engine.profile = ["rules": [String: String]()]
    state.profileName = "Third"
    state.mode = "manual"
    try await expect("new profile", within: 3) { !state.editingLocked }
    precondition(!state.extras.visual.contains("auto") && !state.extras.visual.contains("reuse"))
    precondition(state.extras.visual.contains("save"))
    state.mode = "none"
    precondition(!state.extras.visual.contains("save") && !state.extras.visual.contains("auto"))
  }

  @MainActor private static func checkInitialRepair() async throws {
    let (state, engine) = try await fixtureProfile()
    let name = nameStyle
    state.mode = "none"
    engine.profile = ["ok": false]
    state.profileName = "Repair"
    state.mode = "manual"
    try await expect("broken terms", within: 3) { state.glossaryAccess == .repair }
    state.terms = [Term(source: "Lake", target: "Lac")]
    engine.saved = ["rules": ["Lake": "Lac"]]
    engine.profile = [
      "rules": ["Lake": "Lac"], "options": ["visual": ["types", "size"]],
      "styles": ["b": [name]],
    ]
    state.saveTerms(replace: true)
    try await expect("repair", within: 3) { !state.editingLocked }
    precondition(state.library.count == 1 && state.extras.visual == ["types", "size"])
    precondition(state.terms.first?.target == "Lac")
  }

  private static func checkStyleRange() {
    for start in [0.98, 0.985, 0.99, 0.995] {
      let span = 1 - start
      let box = [start, start, span, span]
      let position = 0.0...(start < 0.99 ? 98.0 : 99.0)
      let extent: ClosedRange<Double>? = start == 0.98 ? 1...2 : nil
      for i in 0..<4 {
        let range = styleRange(box, i)
        precondition(range == (i < 2 ? position : extent), "edge at \(start), axis \(i)")
        if let range {
          precondition(range.upperBound - range.lowerBound >= 1)
          precondition(i < 2 || start + range.upperBound / 100 <= 1)
        }
      }
    }
    precondition(styleRange([0, 0, 1, 1], 0) == nil)
    precondition(styleRange([0, 0, 1, 1], 2) == 1...100)
  }

  @MainActor private static func checkLanguageRepair() async throws {
    let (state, engine) = try await fixtureProfile()
    let saved: Message = [
      "rules": ["Lake": "Lac"],
      "options": ["graphics": ["provider": "gemini"], "visual": ["auto", "reuse", "save"]],
    ]
    state.extras.visual = ["types"]
    state.translation.provider = "openai"
    state.translation.token = "fixture"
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
      precondition(state.extras.visual == ["types"] && state.graphics.provider == "off")
      precondition(state.translation.provider == "openai" && state.translation.token == "fixture")
    }
  }
}
