import AppKit
import Carbon

extension Check {
  /// Keys, combinations and buttons, without any device.
  @MainActor static func checkCombinations() {
    for key in [HotKey.t, .h, .x, HotKey(kVK_F13, 0), HotKey(kVK_Space, UInt32(cmdKey | shiftKey))] {
      precondition(HotKey(saved: key.saved) == key, key.saved)
    }
    precondition(HotKey(saved: "r") == nil && HotKey(saved: "1:999") == nil)
    precondition(HotKey.t.label == "⌃⌥T" && HotKey(kVK_F13, 0).label == "F13")
    func press(_ code: Int, _ flags: NSEvent.ModifierFlags) -> HotKey? {
      NSEvent.keyEvent(
        with: .keyDown, location: .zero, modifierFlags: flags, timestamp: 0, windowNumber: 0,
        context: nil, characters: "", charactersIgnoringModifiers: "", isARepeat: false,
        keyCode: UInt16(code)
      ).flatMap { HotKey($0) }
    }
    precondition(press(kVK_ANSI_G, [.control, .option]) == .g)
    precondition(press(kVK_ANSI_G, []) == nil && press(kVK_ANSI_G, .shift) == nil, "typing")
    precondition(press(kVK_F5, [])?.label == "F5")

    let state = MacState(engine: ScriptedEngine())
    precondition(state.setKey(.h, for: .translate) != nil, "two actions, one combination")
    precondition(state.setKey(.g, for: .translate) == nil && state.shortcuts[.translate].key == .g)
    precondition(state.setPad(["Button Y", "Left Shoulder"], for: .translate) == nil)
    precondition(state.setPad(["Left Shoulder"], for: .overlay) != nil, "it would answer first")
    precondition(state.setPad(["Right Shoulder"], for: .overlay) == nil)
    precondition(Shortcuts(saved: state.shortcuts.saved) == state.shortcuts, "saved")
    precondition(Shortcuts(saved: ["translate": ["key": "", "pad": [String]()]])[.translate].isEmpty)
    // Choices saved before an action existed.
    let earlier = Shortcuts(saved: ["translate": ["key": HotKey.r.saved, "pad": [String]()]])
    precondition(earlier == .standard && earlier[.hide].key == .x)
    let taken = Shortcuts(saved: ["overlay": ["key": HotKey.x.saved, "pad": [String]()]])
    precondition(taken[.overlay].key == .x && taken[.hide].isEmpty, "the choice of the user stays")

    let pads = Controllers()
    var presses: [Set<String>] = []
    pads.pressed = { _, new in if !new.isEmpty { presses.append(new) } }
    let id = ObjectIdentifier(state)
    for held in [["A"], ["A"], ["A", "B"], ["B"], []] as [Set<String>] { pads.update(id, held) }
    precondition(presses == [["A"], ["B"]] && pads.count == 2, "\(presses)")
  }

  /// Reads after each input until the page is stable, and never without a reason.
  @MainActor static func checkInputMode(_ window: NSWindow) async throws {
    var focused = true
    let (state, engine) = manualState(window) { focused }
    var inputs: UInt64 = 5
    state.inputs = { inputs }
    state.reading = "input"
    precondition(state.onInput && !state.manual && state.reading == "input" && !state.offline)
    state.offline = true
    engine.loading = false
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "First"]]) }
    state.start()
    try await expect("the first page needs no input", within: 3) { overlay() != nil }
    engine.reading = ["unchanged": true]
    precondition(engine.feeds[0]["snapshot"] as? Bool == true && engine.feeds[0]["again"] == nil)
    try await expect("a second look", within: 3) { engine.feeds.count == 2 }
    precondition(
      engine.feeds[1]["again"] as? Bool == true && engine.feeds[1]["exact"] as? Bool == true)
    try await pause(1.5)
    precondition(engine.feeds.count == 2 && overlay() != nil, "idle, with the translation in view")

    engine.reading = ["blocks": [["text": "Nuova", "box": [0.1, 0.1, 0.3, 0.1]]]]
    inputs += 1
    try await expect("a click reads the new page", within: 3) {
      // The scripted engine also gives the new text to a poll, before any reading of the page.
      engine.feeds.count > 2 && shown().first?["text"] as? String == "Nuova"
    }
    engine.reading = ["unchanged": true]
    try await pause(2.5)
    let settled = engine.feeds.count
    precondition(settled <= 5, "\(settled) readings")
    precondition(engine.count("pause") == 0, "never hidden meanwhile")

    // Holding a direction or clicking quickly is an action, and the overlay would be in the way.
    for _ in 0..<16 {
      inputs += 1
      try await pause(0.1)
    }
    precondition(overlay() == nil && engine.feeds.count == settled, "hidden during an action")
    engine.reading = ["blocks": [["text": "Prova", "box": [0.1, 0.1, 0.3, 0.1]]]]
    try await expect("back at the end", within: 3) { overlay() != nil }

    focused = false
    try await expect("hidden without focus", within: 2) { overlay() == nil }
    focused = true
    try await expect("read again with the focus", within: 3) { overlay() != nil }
    state.stop()
  }

  /// The user can turn everything off and on without losing the session.
  @MainActor static func checkSuspension(_ window: NSWindow) async throws {
    for reading in ["manual", "input", "fast"] {
      let (state, engine) = manualState(window) { true }
      state.reading = reading
      state.offline = true
      state.inputs = { 0 }
      engine.loading = false
      state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "First"]]) }
      state.start()
      try await pause(0.3)
      if reading == "manual" { fire(.g) }
      try await expect("\(reading) translation", within: 3) { overlay() != nil }
      fire(.h)
      precondition(state.suspended && overlay() == nil && engine.count("pause") == 1, reading)
      let before = engine.feeds.count
      fire(.g)
      try await pause(1)
      precondition(engine.feeds.count == before && overlay() == nil && state.active, reading)
      precondition(state.status.contains("⌃⌥H"), state.status)
      fire(.h)
      precondition(!state.suspended)
      if reading == "manual" {
        try await pause(0.5)
        precondition(engine.feeds.count == before, "manual reading waits for its own press")
        fire(.g)
      }
      try await expect("\(reading) resumed", within: 3) { overlay() != nil }
      state.stop()
      precondition(!state.suspended && engine.count("start") == 1)
    }
  }

  /// Takes the translation away, with the session on.
  @MainActor static func checkHiding(_ window: NSWindow) async throws {
    for reading in ["manual", "input", "fast"] {
      let (state, engine) = manualState(window) { true }
      let page = engine.reading
      state.reading = reading
      state.offline = true
      var inputs: UInt64 = 0
      state.inputs = { inputs }
      engine.loading = false
      state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "First"]]) }
      state.start()
      try await pause(0.3)
      if reading == "manual" { fire(.g) }
      try await expect("\(reading) translation", within: 3) { overlay() != nil }
      engine.reading = ["hidden": true]
      fire(.x)
      precondition(overlay() == nil && state.active && !state.suspended, reading)
      precondition(engine.count(reading == "manual" ? "pause" : "hide") == 1, reading)
      let before = engine.feeds.count
      inputs += 1
      try await pause(1)
      precondition(overlay() == nil, "\(reading) stays hidden")
      precondition((engine.feeds.count == before) == (reading == "manual"), "it goes on reading")
      precondition(state.hidden == (reading != "manual") && !state.statusBadge.busy, reading)
      engine.reading = page
      if reading == "manual" { fire(.g) }
      inputs += 1
      try await expect("\(reading) new text", within: 3) { overlay() != nil && !state.hidden }

      if reading != "manual" {
        engine.reading = ["hidden": true]
        fire(.x)
        try await pause(0.3)
        fire(.g)
        precondition(engine.count("show") == 1 && !state.hidden, "shown at the request of the user")
      }
      state.stop()
      state.hideTranslations()
      precondition(engine.count("start") == 1 && !state.hidden, "nothing to hide after a stop")
    }
  }

  /// The paragraphs of a panel share one size and one background, and never overlap.
  @MainActor static func checkPanels() {
    let rows = [0, 40, 80].map { CGRect(x: 0, y: CGFloat($0), width: 200, height: 30) }
    func stack(_ height: CGFloat, limit: CGFloat) -> TranslationCanvas.Stack {
      TranslationCanvas.stack(rows, top: 0, limit: limit, smallest: 0.5) { _, scale in height * scale }
    }
    precondition(stack(30, limit: 120).tops == [0, 40, 80], "the places of the originals")
    let pushed = stack(50, limit: 200)
    precondition(pushed.scale == 1 && pushed.tops == [0, 60, 120], "pushed down \(pushed)")
    let raised = TranslationCanvas.stack(
      rows.map { $0.offsetBy(dx: 0, dy: 60) }, top: 0, limit: 190, smallest: 0.5
    ) { _, _ in 50 }
    precondition(raised.scale == 1 && raised.tops == [20, 80, 140], "pushed up \(raised)")
    let compact = stack(36, limit: 114)
    precondition(compact.scale == 1 && compact.tops == [0, 39, 78], "compress gaps before type")
    let core = CGRect(x: 100, y: 30, width: 120, height: 100)
    let below = CGRect(x: 120, y: 130, width: 90, height: 50)
    let right = CGRect(x: 224, y: 30, width: 100, height: 100)
    let screen = CGRect(x: 0, y: 0, width: 400, height: 200)
    let frame = TranslationCanvas.panelFrame(core, beside: [below, right], in: screen)
    let next = TranslationCanvas.panelFrame(below, beside: [core], in: screen)
    let side = TranslationCanvas.panelFrame(right, beside: [core], in: screen)
    precondition(frame.contains(core) && frame.maxY <= next.minY && frame.maxX <= side.minX)
    precondition(TranslationCanvas.readingTime(20) == 3.5)
    precondition(TranslationCanvas.readingTime(170) == 10)
    precondition(TranslationCanvas.readingTime(1000) == 18)
    // One size and one distance between rows for all, as large as the longest paragraph allows.
    func even(_ heights: [CGFloat]) -> (stack: TranslationCanvas.Stack, pitch: CGFloat) {
      TranslationCanvas.even(rows, top: 0, limit: 120, slack: 2, smallest: 0.5) { i, scale, pitch in
        heights[i] * scale * pitch
      }
    }
    precondition(even([30, 38, 30]).stack.scale == 1 && even([30, 38, 30]).pitch == 1)
    precondition(even([30, 44, 30]).stack.scale == 1 && even([30, 44, 30]).pitch < 1, "closer rows first")
    let less = even([30, 55, 30])
    precondition(less.stack.scale < 1 && less.stack.scale > 0.75, "then smaller letters \(less)")
    precondition(zip(less.stack.tops, rows).allSatisfy { abs($0 - $1.minY) <= 2 }, "\(less)")
    let far = even([30, 90, 30])
    precondition(far.stack.pages.count == 1 && far.stack.tops[2] > 82, "it moves the next one \(far)")
    precondition(TranslationCanvas.natural(line: 20, em: nil) == 16.4)
    precondition(TranslationCanvas.natural(line: 20, em: 14) == 14, "as wide as in the game")
    precondition(TranslationCanvas.natural(line: 20, em: 30) == 16.4, "never taller")
    precondition(TranslationCanvas.natural(line: 20, em: 5) > 11, "still readable")
    let smaller = stack(60, limit: 120)
    precondition(smaller.scale < 1 && smaller.pages.count == 1 && smaller.tops[0] >= -0.5)
    let long = stack(150, limit: 100)
    precondition(long.pages == [0..<1, 1..<2, 2..<3] && long.tops.allSatisfy { $0 == 0 }, "\(long)")

    let label = CGRect(x: 100, y: 0, width: 40, height: 20)
    func wide(_ needed: CGFloat, _ align: String) -> [CGFloat] {
      let place = TranslationCanvas.widened(label, to: needed, from: 90, until: 200, align: align)
      return [place.minX, place.maxX]
    }
    precondition(wide(30, "left") == [100, 140] && wide(80, "left") == [100, 180])
    precondition(wide(80, "right") == [90, 140] && wide(80, "center") == [90, 170])
    precondition(wide(500, "center") == [90, 200], "never over its neighbours")

    let view = TranslationCanvas(frame: NSRect(x: 0, y: 0, width: 400, height: 200))
    func block(_ y: Double, panel: Bool = true) -> Message {
      var block: Message = [
        "text": "Riga", "box": [0.1, y, 0.5, 0.1], "line": 0.1, "rows": 2,
        "style": ["background": "#131211", "color": "#ca3f1a"] as Message,
      ]
      if panel { block["panel"] = 0 }
      return block
    }
    let panel: Message = [
      "box": [0.1, 0.1, 0.5, 0.5], "room": 0.5, "count": 2,
      "style": ["background": "#131211"] as Message,
    ]
    view.panels = [panel]
    view.blocks = [block(0.1), block(0.5)]
    let gap = (x: 120, y: 80)
    precondition(drawing(view).colorAt(x: gap.x, y: gap.y)!.alphaComponent == 1, "one background")
    view.blocks = [block(0.1)]
    precondition(
      drawing(view).colorAt(x: gap.x, y: gap.y)!.alphaComponent == 0,
      "the original of a missing paragraph stays in view")
    let dark = NSColor(srgbRed: 0.075, green: 0.07, blue: 0.067, alpha: 1)
    let red = NSColor(srgbRed: 0.79, green: 0.25, blue: 0.1, alpha: 1)
    precondition(TranslationCanvas.contrast(red, dark) > 2.9, "the choices of a dialogue stay red")
  }
}
