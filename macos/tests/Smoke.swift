import Carbon
import SwiftUI

/// Stands in for the bridge: records every command and answers at once.
@MainActor final class ScriptedEngine: Engine {
  var sent: [(command: String, data: Message)] = []
  var loading = true
  var profile: Message = ["rules": [String: String]()]
  var starting: Message = [:]
  var saved: Message = [:]
  var stopped: Message = [:]
  var reading: Message = ["blocks": [["text": "Prova", "box": [0.1, 0.1, 0.3, 0.1]]]]
  var feeds: [Message] { sent.filter { $0.command == "feed" }.map { $0.data } }
  func count(_ command: String) -> Int { sent.filter { $0.command == command }.count }
  override func send(
    _ cmd: String, _ payload: Message = [:], reply: @escaping (Message) -> Void = { _ in }
  ) {
    sent.append((cmd, payload))
    var answer: Message = ["ok": true, "active": true, "loading": loading]
    if cmd == "start" { answer.merge(starting) { _, new in new } }
    if cmd == "profile" { answer.merge(profile) { _, new in new } }
    if cmd == "save" { answer.merge(saved) { _, new in new } }
    if cmd == "stop" { answer.merge(stopped) { _, new in new } }
    if count("feed") > 0 { answer.merge(reading) { _, new in new } }
    DispatchQueue.main.async { reply(answer) }
  }
}

@main struct Check {
  @MainActor static func main() {
    if CommandLine.arguments.contains(SampleGame.flag) {
      SampleGame.run()
      return
    }
    // Vision can block without honoring a cancellation.
    DispatchQueue.global().asyncAfter(deadline: .now() + 120) { fatalError("checks too slow") }
    MacState.defaults = UserDefaults(suiteName: "it.translategame.checks")!
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    // The area chooser runs a nested modal loop. Keep the application loop alive
    // for the checks that follow the choice, just as in the actual app.
    Task {
      do {
        switch group {
        case "settings": try await checkSettings()
        case "session": try await checkSession()
        case "manual": try await checkManualSession()
        case "outcomes": try await checkOutcomes()
        case "model": try await checkModel()
        default: fatalError("unknown group \(group)")
        }
        print("\(group) OK")
        app.terminate(nil)
      } catch {
        fatalError("Smoke checks interrupted: \(error)")
      }
    }
    app.run()
  }

  static let group = CommandLine.arguments.last ?? ""
  /// Shortcuts are exclusive in the whole Mac, so groups that run together need different ones.
  static let readKey = [
    "settings": HotKey(kVK_ANSI_L), "manual": HotKey(kVK_ANSI_M),
    "outcomes": HotKey(kVK_ANSI_K), "model": HotKey(kVK_ANSI_J),
  ][group] ?? .g
  @MainActor static func setShortcuts(_ state: MacState) {
    state.setKey(readKey, for: .translate)
    if group != "session" { state.setKey(nil, for: .overlay) }
  }

  static let frame = NSRect(x: 120, y: 180, width: 840, height: 660)

  /// The app connected to the real engine, once it knows its models.
  @MainActor static func opened() async throws -> MacState {
    let state = MacState()
    state.duplicate = { false }
    state.open()
    try await expect("catalog", within: 10) { !state.models.isEmpty }
    return state
  }

  @MainActor static func testWindow() -> NSWindow {
    let window = NSWindow(
      contentRect: frame, styleMask: [.titled, .closable, .resizable], backing: .buffered,
      defer: false)
    window.orderFrontRegardless()
    return window
  }

  /// Choices, glossary, profiles, text recognition and drawing. No session, no shortcut.
  @MainActor static func checkSettings() async throws {
    let state = try await opened()
    defer { state.engine.quit() }
    print(
      "model count", state.models.count, "destinations", state.languages.count, "permission",
      state.permission, "windows", state.windows.count)
    precondition(
      state.models.filter { $0.id != "gemma-vision" }.count >= 5 && state.languages.count == 10)
    state.translation.provider = "google"
    precondition(!state.translation.valid && state.translation.model == "nmt")
    precondition(state.googleLimit == 10000)
    state.consent = true
    state.googleLimit = 1000
    precondition(!state.consent)
    state.translation.token = "synthetic"
    precondition(state.translation.valid && state.needsConsent && !state.canJoin && !state.canLink)
    state.deep = true
    precondition(state.reader.provider == "off" && !state.needsImages)
    state.deep = false
    state.translation.provider = "gemini"
    precondition(state.translation.token.isEmpty)
    state.translation.token = "fake"
    state.consent = true
    state.translation.provider = "compatible"
    precondition(state.translation.token.isEmpty && !state.consent)
    state.translation.provider = "local"
    precondition(state.managed == "hy-mt3")
    state.translation.provider = "codex"
    state.translation.model = "gpt-6.3-astra"
    state.translation.effort = "medium"
    precondition(state.needsConsent && state.translation.valid)
    state.analysis.provider = "joint"
    precondition(state.analysis.valid && !state.analysis.remote)
    state.manual = true
    state.deep = true
    state.reader.provider = "claude-code"
    state.reader.model = "sonnet"
    state.imageConsent = true
    state.reader.model = "opus"
    precondition(!state.imageConsent && state.reader.valid)
    state.reader.provider = "local"
    precondition(state.reader.model == "gemma4-e2b" && state.required.contains("gemma-vision"))
    state.reader.provider = "off"
    precondition(state.configurationIssue != nil, "deep analysis needs a model")
    state.deep = false
    state.manual = false
    state.analysis.provider = "off"
    state.translation.provider = "local"
    checkReaderChoice()
    checkFingerprint()
    checkSmallPrint()
    try await checkDenseMenu()
    try await checkModes()
    try await checkModeLanguage()
    checkModeTiming()
    checkReadingChoice()
    try await checkGlossary()
    try await checkProfiles()
    checkArea(state)
    checkSelection()
    checkPickerFit()
    checkRowBounds()
    checkParagraphs()
    checkLinkedModel(state)
    checkPresets(state)
    state.analysis.provider = "joint"
    precondition(state.configurationIssue != nil)
    state.analysis.provider = "off"
    precondition(state.configurationIssue == nil)
    checkCombinations()
    checkPanels()
    checkActivity()
    try await checkScreens()
  }

  /// A window with text, for the groups that read it with a scripted engine.
  @MainActor static func sceneWindow() async throws -> NSWindow {
    let window = testWindow()
    drawScene(window)
    try await pause(0.4)
    return window
  }

  /// Reading on input, and the registered shortcuts.
  @MainActor static func checkSession() async throws {
    let window = try await sceneWindow()
    checkShortcuts()
    try await checkInputMode(window)
    try await checkSuspension(window)
  }

  /// Reading at the press of a shortcut.
  @MainActor static func checkManualSession() async throws {
    let window = try await sceneWindow()
    try await checkManual(window)
    try await checkSecondPress(window)
    try await checkWaitingPress(window)
    try await checkLayoutPicture(window)
  }

  /// What a session says about its readings, also when text recognition is late or fails.
  @MainActor static func checkOutcomes() async throws {
    let window = try await sceneWindow()
    try await checkQuiet(window)
    try await checkCopies(window)
    try await checkLateVision(window)
    try await checkReaderMode(window)
    try await checkAutomaticTimeout(window)
    try await checkFinishedScan(window)
    try await checkEmptyReading(window)
    try await checkLastOutcome(window)
  }

  /// The real engine and model, on a window of this process and on one of another process.
  @MainActor static func checkModel() async throws {
    let state = try await opened()
    defer { state.engine.quit() }
    let rect = frame
    let window = testWindow()
    window.contentView = NSHostingView(rootView: SettingsView(state: state))
    try await Task.sleep(nanoseconds: 400_000_000)
    let id = CGWindowID(window.windowNumber)
    let second = NSWindow(contentRect: rect, styleMask: [.titled], backing: .buffered, defer: false)
    second.orderFrontRegardless()
    try await Task.sleep(nanoseconds: 300_000_000)
    precondition(GameWindow.front(pid: getpid()) == CGWindowID(second.windowNumber))
    second.orderOut(nil)
    try await Task.sleep(nanoseconds: 300_000_000)
    precondition(GameWindow.front(pid: getpid()) == id)
    precondition(
      GameWindow(
        id: id, pid: getpid(), owner: "PathOfExileSteam.exe", title: "", frame: rect, bundle: ""
      ).blocked)
    precondition(
      !GameWindow(
        id: id, pid: getpid(), owner: "Safari", title: "Edgar Allan Poe (2004)", frame: rect,
        bundle: ""
      ).blocked)
    let readings = try await checkScene(window)
    try await checkLocalShortcut(window, state)
    let label = NSTextField(labelWithString: "")
    label.alignment = .center
    label.font = NSFont.systemFont(ofSize: 38, weight: .medium)
    label.textColor = .white
    let box = NSView(frame: rect)
    box.wantsLayer = true
    box.layer?.backgroundColor = NSColor.black.cgColor
    box.addSubview(label)
    label.frame = NSRect(x: 0, y: 40, width: rect.width, height: 70)
    window.contentView = box
    let mock = GameWindow(
      id: id, pid: getpid(), owner: "Test", title: "Test", frame: rect, bundle: "Test")
    func rpc(_ command: String, _ data: Message = [:]) async -> Message {
      await withCheckedContinuation { wait in
        state.engine.send(command, data) { wait.resume(returning: $0) }
      }
    }
    var reply = await rpc(
      "start", ["model": "hy-mt3", "target": "it", "profile": "", "offline": true])
    while reply["loading"] as? Bool == true {
      try await Task.sleep(nanoseconds: 100_000_000)
      reply = await rpc("status")
    }
    precondition(reply["active"] as? Bool == true)
    let pageStart = Date()
    let page: Message = ["blocks": readings, "area": Selection.unit.fractions]
    _ = await rpc("feed", page)
    var result = await rpc("feed", page)
    var items = result["blocks"] as? [Message] ?? []
    // A label being written counts too, so wait for the last one to be complete.
    func complete(_ reply: Message) -> Bool {
      (reply["diag"] as? Message)?["phase"] as? String == "ready"
        && (reply["diag"] as? Message)?["shown"] as? Int == 4
    }
    while !(items.count == 4 && complete(result)) && Date().timeIntervalSince(pageStart) < 30 {
      try await Task.sleep(nanoseconds: 100_000_000)
      result = await rpc("status")
      items = result["blocks"] as? [Message] ?? []
    }
    precondition(items.count == 4 && result["active"] as? Bool == true)
    // Vision may also read the three window controls as a numeric counter.
    for line in readings where (line["text"] as? String)?.contains(where: { $0.isLetter }) == true {
      guard let original = line["box"] as? [Double], original.count == 4 else {
        preconditionFailure()
      }
      precondition(
        items.contains { entry in
          guard let box = entry["box"] as? [Double], box.count == 4 else { return false }
          return zip(box, original).allSatisfy { abs($0 - $1) < 0.01 }
            && entry["text"] as? String != line["text"] as? String
        })
    }
    print("page", items.compactMap { $0["text"] as? String }, Date().timeIntervalSince(pageStart))
    state.pageOverlay.show(items, on: rect)
    try await Task.sleep(nanoseconds: 250_000_000)
    state.pageOverlay.hide()
    _ = await rpc("pause")
    // A single manual observation must return all four cached labels in its first reply.
    let repeatStart = Date()
    let repeated = await rpc("feed", ["blocks": readings, "area": Selection.unit.fractions, "snapshot": true])
    let cached = repeated["blocks"] as? [Message] ?? []
    precondition(cached.count == 4 && cached.compactMap { $0["text"] as? String }
      == items.compactMap { $0["text"] as? String })
    print("cached page", cached.count, Date().timeIntervalSince(repeatStart))
    _ = await rpc("pause")
    for line in ["Open the gate.", "Bring me 14 keys."] {
      label.stringValue = line
      window.display()
      try await Task.sleep(nanoseconds: 300_000_000)
      var translated = ""
      for _ in 0..<12 {
        let reading = await Task.detached {
          WindowOCR.scan(mock, band: "bottom", picture: false, timeout: 60)?.text
        }.value
        guard let reading else { throw CocoaError(.fileReadNoPermission) }
        let status = await rpc("feed", ["text": reading])
        translated = status["text"] as? String ?? ""
        if !translated.isEmpty && translated != reading { break }
        try await Task.sleep(nanoseconds: 200_000_000)
      }
      print("sample", translated)
      precondition(
        !translated.isEmpty
          && (line.hasPrefix("Open")
            ? translated.lowercased().contains("cancell") : translated.contains("14"))
      )
      let info = WindowOCR.scan(mock, band: "bottom", picture: true, timeout: 10)
      precondition(info?.picture.flatMap(WindowOCR.png)?.hasPrefix("iVBOR") == true && info?.box.count == 4)
      state.pageOverlay.show(
        [
          [
            "text": translated, "box": [0.05, 0.65, 0.9, 0.3],
            "style": [
              "confidence": 0.95, "font": "serif", "color": "#ffffff", "background": "#141416",
            ] as Message,
          ],
          ["text": "Prosegui", "box": [0.05, 0.2, 0.2, 0.05]],
        ], on: rect)
      try await Task.sleep(nanoseconds: 200_000_000)
      state.pageOverlay.hide()
      _ = await rpc("pause")
    }
    _ = await rpc("stop")
    window.orderOut(nil)
    try await checkOtherProcess(state)
  }

  static func pause(_ seconds: Double) async throws {
    try await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
  }

  /// The translation on screen, if any.
  @MainActor static func overlay() -> NSWindow? {
    NSApp.windows.first { $0.isVisible && $0.contentView is TranslationCanvas }
  }
  @MainActor static func shown() -> [Message] {
    (overlay()?.contentView as? TranslationCanvas)?.blocks ?? []
  }

  /// Delivers the event of a registered combination without touching the keyboard.
  static func fire(_ key: HotKey) {
    var event: EventRef?
    CreateEvent(
      nil, OSType(kEventClassKeyboard), UInt32(kEventHotKeyPressed), 0, 0, &event)
    var id = EventHotKeyID(signature: Shortcut.signature, id: key.id)
    SetEventParameter(
      event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
      MemoryLayout<EventHotKeyID>.size, &id)
    SendEventToEventTarget(event, GetApplicationEventTarget())
  }

  /// Each combination reaches only its own action, and a taken one is refused.
  @MainActor static func checkShortcuts() {
    var presses: [HotKey] = []
    let first = Shortcut(.g, exclusive: true) { presses.append(.g) }
    let second = Shortcut(.y, exclusive: true) { presses.append(.y) }
    precondition(first.registered && second.registered, "free combinations")
    precondition(!Shortcut(.g, exclusive: true) {}.registered, "taken combination")
    fire(.g)
    fire(.y)
    precondition(presses == [.g, .y], "routing \(presses)")
  }

  /// A session on the synthetic window, with a scripted bridge and a chosen focus.
  @MainActor static func manualState(_ window: NSWindow, focused: @escaping () -> Bool)
    -> (MacState, ScriptedEngine)
  {
    let engine = ScriptedEngine()
    let state = MacState(engine: engine)
    state.duplicate = { false }
    let game = GameWindow(
      id: CGWindowID(window.windowNumber), pid: getpid(), owner: "Test", title: "Test",
      frame: window.frame, bundle: "Test")
    state.locate = { ($0, focused()) }
    state.windows = [game]
    state.selected = game.id
    state.models = ["hy-mt3", "gemma-vision"].map {
      MacModel(id: $0, name: $0, size: 1, installed: true, present: true)
    }
    state.delay = 0
    state.offline = true
    state.manual = true
    precondition(!state.offline, "a different way of reading needs a new confirmation")
    state.offline = true
    setShortcuts(state)
    precondition(state.offline && state.canStart, "the combination keeps the confirmation")
    return (state, engine)
  }

  /// One reading per press, and nothing on screen after a loss of focus.
  @MainActor static func checkManual(_ window: NSWindow) async throws {
    var focused = true
    let (state, engine) = manualState(window) { focused }
    var taken: Shortcut? = Shortcut(readKey, exclusive: true) {}
    precondition(taken?.registered == true)
    state.start()
    precondition(
      !state.active && state.offline && engine.sent.isEmpty && state.status.contains(readKey.label),
      "conflict \(state.status)")
    taken = nil

    state.start()
    precondition(state.active && !Shortcut(readKey, exclusive: true) {}.registered, "registered")
    try await pause(0.3)
    fire(readKey)
    try await pause(0.5)
    precondition(engine.feeds.isEmpty, "no reading while the model loads")
    precondition(state.statusBadge.busy, "the press was received")
    engine.loading = false
    try await expect("the press is served when the model is ready", within: 2) {
      engine.feeds.count == 1 && overlay() != nil
    }
    try await pause(0.6)
    precondition(engine.feeds.count == 1, "one reading per press")
    let feed = engine.feeds[0]
    precondition(
      feed["snapshot"] as? Bool == true && (feed["blocks"] as? [Message])?.isEmpty == false
        && feed["area"] as? [Double] == unit.fractions && feed["image"] == nil, "snapshot")
    precondition(engine.sent.last?.command == "status", "results are polled")
    precondition(overlay()?.ignoresMouseEvents == true, "passive overlay")

    engine.reading = ["unchanged": true]
    fire(readKey)
    try await expect("hidden", within: 3) { overlay() == nil }
    precondition(engine.feeds.count == 2 && engine.feeds[1]["again"] as? Bool == true, "compared")
    try await pause(0.6)
    precondition(engine.sent.last?.command == "pause", "idle after hiding")
    engine.reading = ["blocks": [["text": "Prova", "box": [0.1, 0.1, 0.3, 0.1]]]]

    fire(readKey)
    try await pause(2)
    precondition(engine.feeds.count == 3 && overlay() != nil, "second reading")
    focused = false
    try await pause(0.3)
    precondition(overlay() == nil && engine.sent.last?.command == "pause", "focus lost")
    focused = true
    try await pause(0.6)
    precondition(engine.feeds.count == 3 && overlay() == nil, "idle when the focus returns")

    focused = false
    fire(readKey)
    precondition(
      state.statusBadge.content != nil && !state.statusBadge.busy, "the reason is over the game")
    try await pause(0.3)
    focused = true
    try await pause(0.6)
    precondition(engine.feeds.count == 3 && overlay() == nil, "no reading out of focus")

    fire(readKey)
    fire(readKey)
    try await pause(2)
    precondition(engine.feeds.count == 4 && overlay() != nil, "a second press cancels nothing")
    precondition(!state.activity.text.contains("Prova"), "no game text in the activity")

    let find = state.locate
    state.locate = { _ in nil }
    try await pause(0.25)
    state.locate = find
    try await pause(0.6)
    precondition(state.active && overlay() != nil, "the window was missing for a moment")

    state.stop()
    precondition(state.canStart, "the same choices need no new confirmation")
    state.start()
    state.locate = { _ in nil }
    try await expect("a closed window ends the session", within: 2) { !state.active }
    precondition(state.status.contains("closed") && state.activity.text.contains("closed"))
    state.locate = find
    precondition(Shortcut(readKey, exclusive: true) {}.registered, "released on stop")
  }

  /// With a translation in view, new text replaces it and the same page only hides it.
  @MainActor static func checkSecondPress(_ window: NSWindow) async throws {
    let (state, engine) = manualState(window) { true }
    engine.loading = false
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "First"]]) }
    state.start()
    try await pause(0.3)
    fire(readKey)
    try await expect("first page", within: 2) { overlay() != nil }
    precondition(engine.feeds.last?["again"] == nil)

    engine.reading = ["blocks": [["text": "Nuova", "box": [0.1, 0.1, 0.3, 0.1]]]]
    fire(readKey)
    try await expect("one press for new text", within: 2) {
      shown().first?["text"] as? String == "Nuova"
    }
    precondition(engine.feeds.count == 2 && engine.count("pause") == 0, "never hidden meanwhile")
    precondition(engine.feeds.last?["again"] as? Bool == true)

    engine.reading = ["unchanged": true]
    fire(readKey)
    try await expect("the same page is hidden", within: 2) { overlay() == nil }
    precondition(engine.feeds.count == 3 && engine.count("pause") == 1)
    try await pause(0.3)
    precondition(state.status.hasPrefix("Press") && engine.feeds.count == 3, state.status)

    engine.reading = ["blocks": [["text": "Prova", "box": [0.1, 0.1, 0.3, 0.1]]]]
    fire(readKey)
    try await expect("shown again", within: 2) { overlay() != nil }
    precondition(engine.feeds.last?["again"] == nil)
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result() }
    fire(readKey)
    try await expect("a page without text hides the old one", within: 2) { overlay() == nil }
    state.stop()
  }

  /// A press waits for the accurate recognizer, and the confirmations last until a choice changes.
  @MainActor static func checkWaitingPress(_ window: NSWindow) async throws {
    let (state, engine) = manualState(window) { true }
    engine.loading = false
    let release = DispatchSemaphore(value: 0)
    state.warm = { _ = release.wait(timeout: .now() + 6) }
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "First"]]) }
    state.accurateOCR = true
    state.translation.provider = "codex"
    state.delay = 5
    state.offline = true
    precondition(state.startIssue?.contains("text") == true, state.startIssue ?? "")
    state.start()
    precondition(!state.active && state.status == state.startIssue, "it says what is missing")
    state.consent = true
    state.start()
    try await pause(0.3)
    fire(readKey)
    try await pause(0.3)
    precondition(engine.feeds.isEmpty && state.statusBadge.busy, "waiting for Vision")
    release.signal()
    try await expect("served, without the delay of the other modes", within: 2) {
      engine.feeds.count == 1 && overlay() != nil
    }
    try await expect("done", within: 1) { !state.statusBadge.busy }
    state.stop()
    precondition(state.statusBadge.content == nil && state.offline && state.consent)
    engine.sent = []
    state.start()
    precondition(state.active, "started again with the same choices")
    try await pause(0.3)
    state.showStatus = false
    fire(readKey)
    try await expect("second session", within: 2) { overlay() != nil }
    precondition(state.statusBadge.content == nil, "the symbol is off")
    state.showStatus = true
    state.stop()
    state.translation.model = "gpt-6-luna"
    precondition(!state.offline && !state.consent, "another model needs a new confirmation")
  }

  @MainActor static func checkActivity() {
    let log = ActivityLog()
    log.add("A")
    log.add("A")
    precondition(log.lines.count == 1 && log.text.hasSuffix("A ×2"))
    for n in 0..<300 { log.add("\(n)") }
    precondition(log.lines.count == ActivityLog.limit && log.lines.last?.text == "299")
  }

  /// The engine receives one picture, only for a screen it does not know.
  @MainActor static func checkLayoutPicture(_ window: NSWindow) async throws {
    let (state, engine) = manualState(window) { true }
    engine.loading = false
    state.deep = true
    state.offline = true
    precondition(!state.canStart, "deep analysis needs a model")
    state.reader.provider = "local"
    state.offline = true
    let drawing = CGContext(
      data: nil, width: 40, height: 20, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    state.scan = { _, _, picture, _, _, _, _ in
      precondition(picture, "the page to learn is the one just read")
      return WindowOCR.Result(lines: [["text": "Test"]], picture: drawing?.makeImage())
    }
    state.start()
    let ai = engine.sent.first { $0.command == "start" }?.data["ai"] as? Message
    precondition(ai?["deep"] as? Bool == true && ai?["layout"] != nil, "deep session")
    try await pause(0.3)
    let block: Message = ["text": "Prova", "box": [0.1, 0.1, 0.3, 0.1]]
    engine.reading = [
      "blocks": [block], "picture": true, "layout": ["state": "new", "count": 0] as Message,
    ]
    fire(readKey)
    try await expect("picture", within: 2) { engine.count("picture") > 0 }
    try await pause(0.4)
    precondition(engine.count("picture") == 1, "one picture for each reading")
    precondition(engine.feeds.allSatisfy { $0["image"] == nil }, "translation does not wait for it")
    precondition(
      engine.sent.first { $0.command == "picture" }?.data["image"] as? String != nil, "encoded")
    engine.reading = ["blocks": [block], "layout": ["state": "ready", "count": 1] as Message]
    try await expect("learned", within: 2) { state.layoutState == "ready" && state.layoutCount == 1 }
    state.learnAgain()
    precondition(engine.count("learn") == 1)
    state.stop()

    state.useScreens = false
    precondition(!state.offline && !state.deepActive, "nothing is learned without the screens")
    state.offline = true
    state.scan = { _, _, picture, _, _, _, _ in
      precondition(!picture)
      return WindowOCR.Result(lines: [["text": "Test"]])
    }
    state.start()
    let off = engine.sent.last { $0.command == "start" }?.data
    precondition((off?["ai"] as? Message)?["deep"] as? Bool == false)
    precondition((off?["ai"] as? Message)?["screens"] as? Bool == false)
    precondition((off?["options"] as? Message)?["screens"] as? Bool == false, "saved")
    state.stop()
  }

  /// Use the real bridge on the synthetic window. No system input is sent.
  @MainActor static func checkLocalShortcut(_ window: NSWindow, _ app: MacState) async throws {
    let state = MacState(engine: app.engine)
    state.duplicate = { false }
    let game = GameWindow(
      id: CGWindowID(window.windowNumber), pid: getpid(), owner: "Test", title: "Test",
      frame: window.frame, bundle: "Test")
    state.locate = { ($0, true) }
    state.windows = [game]
    state.selected = game.id
    state.models = app.models
    state.delay = 0
    state.manual = true
    setShortcuts(state)
    state.offline = true
    state.start()
    defer { state.stop() }
    let deadline = Date().addingTimeInterval(60)
    while state.active && !state.status.hasPrefix("Press") && Date() < deadline {
      try await pause(0.1)
    }
    precondition(state.active && state.status.hasPrefix("Press"), "manual start")
    for _ in 0..<2 {
      let start = Date()
      fire(readKey)
      while state.active && shown().count < 4 && Date() < deadline {
        try await pause(0.05)
      }
      precondition(shown().count == 4, "manual translation")
      // The last block is written word by word. Until it ends, a press only confirms the reading.
      try await expect("the end of the page", within: 5) { state.lastOutcome.hasSuffix("4 of 4") }
      print("manual OCR + overlay", shown().count, Date().timeIntervalSince(start))
      fire(readKey)
      while !shown().isEmpty && Date() < deadline { try await pause(0.05) }
      precondition(shown().isEmpty, "dismiss")
    }
  }

  static let unit = CGRect(x: 0, y: 0, width: 1, height: 1)

  static func near(_ a: CGRect?, _ b: CGRect, _ tolerance: CGFloat = 0.001) -> Bool {
    guard let a else { return false }
    return abs(a.minX - b.minX) <= tolerance && abs(a.minY - b.minY) <= tolerance
      && abs(a.width - b.width) <= tolerance && abs(a.height - b.height) <= tolerance
  }

  /// The whole window is read by default, and a new area needs a new confirmation.
  @MainActor static func checkArea(_ state: MacState) {
    precondition(state.band == "whole" && state.area == unit)
    let game = GameWindow(
      id: 4_000_000_001, pid: getpid(), owner: "Fixture", title: "Fixture", frame: .zero,
      bundle: "com.valvesoftware.steam.4000000001")
    state.windows = [game]
    state.selected = game.id
    precondition(state.mode == "auto" && state.band == "whole", "recognized game")
    state.selected = 0
    state.windows = []

    state.translation.provider = "codex"
    let choice = state.translation.json
    state.offline = true
    state.consent = true
    state.imageConsent = true
    state.area = CGRect(x: 0.25, y: 0.5, width: 0.5, height: 0.25)
    precondition(!state.offline && !state.consent && !state.imageConsent, "area revokes")
    precondition(state.translation.json == choice, "revoking keeps the choices")
    state.area = unit
    state.translation.provider = "local"
  }

  /// A drag in view points, from the top left, becomes fractions of the view.
  @MainActor static func checkSelection() {
    let size = CGSize(width: 800, height: 600)
    func drag(_ x: CGFloat, _ y: CGFloat, _ u: CGFloat, _ v: CGFloat) -> CGRect? {
      Selection.rect(from: CGPoint(x: x, y: y), to: CGPoint(x: u, y: v), in: size)
    }
    let middle = CGRect(x: 0.25, y: 0.25, width: 0.5, height: 0.5)
    precondition(near(drag(200, 150, 600, 450), middle), "forward")
    precondition(near(drag(600, 450, 200, 150), middle), "inverted")
    precondition(
      near(drag(-50, -20, 400, 300), CGRect(x: 0, y: 0, width: 0.5, height: 0.5)), "top left edge")
    precondition(
      near(drag(400, 300, 900, 700), CGRect(x: 0.5, y: 0.5, width: 0.5, height: 0.5)),
      "bottom right edge")
    precondition(drag(200, 150, 200, 150) == nil, "click")
    precondition(drag(200, 150, 600, 151) == nil, "tiny")
    precondition(drag(-90, 100, -10, 400) == nil, "outside")
  }

  /// One service for everything also decides where the images go.
  @MainActor static func checkLinkedModel(_ state: MacState) {
    state.manual = true
    state.deep = true
    state.translation.provider = "codex"
    state.reader.provider = "local"
    state.linked = false
    precondition(
      state.effectiveReader.json == state.reader.json && !state.needsImages, "separate")
    state.consent = true
    state.imageConsent = true
    state.linked = true
    precondition(!state.consent && !state.imageConsent, "linking changes the destination")
    precondition(state.effectiveReader.json == state.translation.json, "linked")
    precondition(state.needsConsent && state.needsImages, "linked consents")
    state.translation.provider = "claude-code"
    precondition(state.effectiveReader.provider == "claude-code", "follows the translator")
    state.consent = true
    precondition(!state.imageConsent)
    state.imageConsent = true
    state.linked = false
    precondition(!state.consent && !state.imageConsent, "unlinking changes the destination")
    precondition(state.effectiveReader.provider == "local", "separate choice kept")
    state.reader.provider = "off"
    state.deep = false
    state.deep = true
    precondition(
      state.reader.provider == "claude-code", "the translation service is the first choice")
    state.deep = false
    state.manual = false
    precondition(!state.needsImages)
    state.reader.provider = "off"
    state.translation.provider = "local"
  }

  /// A preset changes the pace only.
  @MainActor static func checkPresets(_ state: MacState) {
    state.terms = [Term(source: "Guild", target: "Gilda")]
    state.area = CGRect(x: 0.25, y: 0.5, width: 0.5, height: 0.25)
    func choices() -> [String] {
      [
        "\(state.translation)", "\(state.analysis)", "\(state.reader)", "\(state.linked)",
        "\(state.terms)", state.band, "\(state.area)",
      ]
    }
    let before = choices()
    var pauses: [Int] = []
    for name in ["fast", "balanced", "eco"] {
      state.preset(name)
      precondition(choices() == before, name)
      precondition(
        state.extras.timing.values.allSatisfy {
          $0.count == 2 && (0...300_000).contains($0[0]) && (1...180).contains($0[1])
        }, name)
      pauses.append(state.extras.timing["ocr"]?[0] ?? -1)
    }
    precondition(pauses[0] < pauses[1] && pauses[1] < pauses[2], "pace \(pauses)")
    state.preset("balanced")
    state.translation.provider = "codex"
    precondition(state.extras.timing["translation"] == [1000, 90])
    state.translation.provider = "local"
    precondition(state.extras.timing["translation"] == [0, 30])
    state.terms = []
    state.area = unit
  }

  static let entries = [
    ("The old vault", NSRect(x: 270, y: 540, width: 300, height: 50)),
    ("Open the gate", NSRect(x: 60, y: 300, width: 300, height: 50)),
    ("Walk away", NSRect(x: 500, y: 300, width: 300, height: 50)),
    ("Bring me the silver key", NSRect(x: 170, y: 60, width: 500, height: 50)),
  ]

  /// A title, two choices and a dialogue.
  @MainActor static func drawScene(_ window: NSWindow) {
    let scene = NSView(frame: frame)
    scene.wantsLayer = true
    scene.layer?.backgroundColor = NSColor.black.cgColor
    for (text, place) in entries {
      let label = NSTextField(labelWithString: text)
      label.font = NSFont.systemFont(ofSize: 32, weight: .medium)
      label.textColor = .white
      label.alignment = .center
      label.frame = place
      scene.addSubview(label)
    }
    window.contentView = scene
    window.display()
  }

  /// Reads the scene in place, then one choice alone.
  @MainActor static func checkScene(_ window: NSWindow) async throws -> [Message] {
    drawScene(window)
    try await Task.sleep(nanoseconds: 300_000_000)
    let frame = window.frame
    let source = GameWindow(
      id: CGWindowID(window.windowNumber), pid: getpid(), owner: "Test", title: "Test",
      frame: frame, bundle: "Test")
    // The content sits at the bottom of the captured window, below the title bar.
    func fraction(_ r: NSRect) -> CGRect {
      CGRect(
        x: r.minX / frame.width, y: 1 - r.maxY / frame.height, width: r.width / frame.width,
        height: r.height / frame.height)
    }
    func box(_ line: Message) -> CGRect? {
      guard let b = line["box"] as? [Double], b.count == 4 else { return nil }
      return CGRect(x: b[0], y: b[1], width: b[2], height: b[3])
    }

    let whole = await Task.detached {
      WindowOCR.scan(source, band: "whole", picture: false, timeout: 60)
    }.value
    let lines = whole?.lines ?? []
    for (text, place) in entries {
      let found = lines.first { $0["text"] as? String == text }.flatMap(box)
      precondition(
        found.map { fraction(place).insetBy(dx: -0.01, dy: -0.01).contains($0) } == true,
        "\(text) \(lines)")
    }

    let area = fraction(entries[1].1.insetBy(dx: -20, dy: -40))
    let part = await Task.detached {
      WindowOCR.scan(source, band: "custom", picture: true, timeout: 10, area: area)
    }.value
    precondition(part?.lines.compactMap { $0["text"] as? String } == ["Open the gate"], "crop")
    let local = part?.lines.first.flatMap(box) ?? .zero
    precondition(
      abs(local.midX - 0.5) < 0.05 && abs(local.midY - 0.5) < 0.1 && local.width > 0.4,
      "box relative to the crop \(local)")
    let expected: CGFloat = area.width * frame.width / (area.height * frame.height)
    let ratio = CGFloat(part?.picture?.width ?? 0) / CGFloat(part?.picture?.height ?? 1)
    precondition(abs(ratio - expected) < 0.1, "picture limited to the crop")
    return lines
  }
}
