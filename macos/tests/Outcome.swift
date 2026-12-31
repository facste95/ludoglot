import SwiftUI

/// A separate process with a fixed line next to a changing counter, as in a game.
@MainActor enum SampleGame {
  static let flag = "--sample"
  static let text = "Open the gate."
  static let place = NSRect(x: 30, y: 114, width: 550, height: 65)

  static func run() {
    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    let window = NSWindow(
      contentRect: NSRect(x: 0, y: 0, width: 610, height: 330), styleMask: [.titled],
      backing: .buffered, defer: false)
    window.title = "Synthetic sample"
    window.backgroundColor = .black
    let line = NSTextField(labelWithString: text)
    let counter = NSTextField(labelWithString: "Gold 12")
    let toolbar = NSTextField(labelWithString: "Close preview")
    toolbar.frame = place.offsetBy(dx: 0, dy: 130)
    toolbar.isHidden = true
    line.frame = place
    counter.frame = place.offsetBy(dx: 0, dy: -104)
    for label in [line, counter, toolbar] {
      label.font = NSFont.systemFont(ofSize: 34, weight: .medium)
      label.textColor = .white
      label.alignment = .center
      window.contentView?.addSubview(label)
    }
    window.center()
    app.finishLaunching()
    window.makeKeyAndOrderFront(nil)
    app.activate(ignoringOtherApps: true)
    // A failed check cannot clean up, so the sample also ends without its parent.
    let parent = getppid()
    let end = Date().addingTimeInterval(90)
    var gold = 12
    Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { _ in
      if getppid() != parent || Date() > end { exit(0) }
      gold += 1
      counter.stringValue = "Gold \(gold)"
    }
    FileHandle.standardInput.readabilityHandler = { pipe in
      let action = pipe.availableData
      DispatchQueue.main.async {
        switch String(decoding: action, as: UTF8.self) {
        case "blank":
          line.isHidden = true
          toolbar.isHidden = false
          return
        case "resize":
          window.setContentSize(CGSize(width: 750, height: 330))
          line.frame = place.offsetBy(dx: 70, dy: 0)
          line.isHidden = false
          return
        case "settings": break
        default: exit(0)
        }
        // Hand the focus back explicitly. An activation request alone can be ignored.
        if let receiver = NSRunningApplication(processIdentifier: parent) {
          app.yieldActivation(to: receiver)
          receiver.activate(from: .current)
        }
      }
    }
    app.run()
  }
}

extension Check {
  @MainActor static func expect(
    _ message: @autoclosure () -> String, within seconds: Double, _ condition: () -> Bool
  ) async throws {
    let end = Date().addingTimeInterval(seconds)
    while !condition() {
      precondition(Date() < end, message())
      try await pause(0.05)
    }
  }

  static func answer(_ phase: String, raw: Int, kept: Int, shown: Int) -> Message {
    let block: Message = ["text": "Prova", "box": [0.1, 0.1, 0.3, 0.1]]
    let diag: Message = ["phase": phase, "raw": raw, "kept": kept, "shown": shown]
    return ["blocks": Array(repeating: block, count: shown), "diag": diag]
  }

  @MainActor static func settings(_ state: MacState) -> NSWindow {
    let window = NSWindow(
      contentRect: NSRect(x: 60, y: 120, width: 840, height: 660), styleMask: [.titled],
      backing: .buffered, defer: false)
    window.isReleasedWhenClosed = false
    window.contentView = NSHostingView(rootView: SettingsView(state: state))
    window.orderFrontRegardless()
    return window
  }

  /// What the user reads at the bottom of the settings, whatever words it uses.
  @MainActor static func sessionBar(_ window: NSWindow) async throws -> String {
    try await pause(0.4)
    let source = GameWindow(
      id: CGWindowID(window.windowNumber), pid: getpid(), owner: "Test", title: "Test",
      frame: window.frame, bundle: "Test")
    let text = await Task.detached {
      WindowOCR.scan(source, band: "bottom", timeout: 30, accurate: true)?.text
    }.value
    precondition(text?.isEmpty == false, "settings not readable")
    return text ?? ""
  }

  @MainActor static func checkCopies(_ window: NSWindow) async throws {
    let (state, engine) = manualState(window) { true }
    state.duplicate = { true }
    state.start()
    precondition(!state.active && engine.count("start") == 0, "another copy opened after launch")
    state.mode = "manual"
    state.profileName = "Test"
    try await pause(0.1)
    state.saveTerms()
    state.install("hy-mt3")
    state.uninstall("hy-mt3")
    precondition(
      engine.count("save") + engine.count("install") + engine.count("uninstall") == 0,
      "another instance is using the profile and models")
    state.duplicate = { false }
    state.offline = true
    state.start()
    precondition(state.active && engine.count("start") == 1, "retry after other copy exits")
    state.duplicate = { true }
    state.checkCopies()
    precondition(state.otherCopy && !state.active && engine.count("stop") == 1 && !state.offline)
  }

  /// A session that shows nothing new must not redraw the settings at every tick.
  @MainActor static func checkQuiet(_ window: NSWindow) async throws {
    var focused = true
    let (state, engine) = manualState(window) { focused }
    engine.loading = false
    engine.reading = answer("ready", raw: 2, kept: 1, shown: 1)
    state.reading = "fast"
    state.offline = true
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "Test"]]) }
    state.start()
    try await expect("translation", within: 3) { overlay() != nil }
    var changes = 0
    let watch = state.objectWillChange.sink { changes += 1 }
    defer { watch.cancel() }
    for phase in [true, false] {
      focused = phase
      try await pause(0.4)
      changes = 0
      try await pause(1)
      precondition(changes == 0, "\(changes) redraws, focus \(phase)")
    }
    state.stop()
  }

  /// Simulate a Vision call which ignores its cancellation and delivers a late result.
  @MainActor static func checkLateVision(_ window: NSWindow) async throws {
    let (state, engine) = manualState(window) { true }
    engine.loading = false
    state.extras.timing["ocr"] = [250, 1]
    state.offline = true
    let release = DispatchSemaphore(value: 0)
    state.scan = { _, _, _, _, _, _, _ in
      _ = release.wait(timeout: .now() + 6)
      return WindowOCR.Result(lines: [["text": "Late"]])
    }
    state.start()
    try await pause(0.3)
    fire(readKey)
    try await expect("warn before Vision returns", within: 2) {
      !state.lastOutcome.isEmpty && engine.count("pause") == 1
    }
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "New"]]) }
    fire(readKey)
    try await pause(0.2)
    precondition(engine.feeds.isEmpty, "no parallel scans")
    release.signal()
    try await expect("the press is served after the late scan", within: 2) {
      engine.feeds.count == 1
    }
    let text = (engine.feeds[0]["blocks"] as? [Message])?.first?["text"] as? String
    precondition(text == "New", "no late result")
    state.stop()
    precondition(state.lastOutcome.isEmpty)
  }

  /// Vision finishes on time, but the main thread processes the result and timer together.
  @MainActor static func checkFinishedScan(_ window: NSWindow) async throws {
    let (state, engine) = manualState(window) { true }
    engine.loading = false
    state.manual = false
    state.extras.timing["ocr"] = [200, 1]
    state.offline = true
    let result = WindowOCR.Result(lines: [["text": "Test"]])
    state.scan = { _, _, _, _, _, _, _ in
      DispatchQueue.main.async {
        state.scan = { _, _, _, _, _, _, _ in result }
        Thread.sleep(forTimeInterval: 1.4)
      }
      Thread.sleep(forTimeInterval: 0.6)
      return result
    }
    state.start()
    try await expect("a completed scan must not stall the session", within: 3) {
      engine.feeds.count > 1
    }
    state.stop()
  }

  @MainActor static func checkReaderMode(_ window: NSWindow) async throws {
    for choice in [false, true] {
      let (state, engine) = manualState(window) { true }
      engine.loading = false
      state.manual = false
      precondition(!state.accurateOCR)
      state.warm = { _ in }
      state.accurateOCR = choice
      state.scan = { _, _, _, _, accurate, _, _ in
        precondition(accurate == choice)
        return WindowOCR.Result(timedOut: true)
      }
      state.offline = true
      state.start()
      try await expect("reader mode", within: 2) { !state.lastOutcome.isEmpty }
      precondition(state.lastOutcome.contains("reopen") == choice)
      state.stop()
    }
  }

  @MainActor static func checkAutomaticTimeout(_ window: NSWindow) async throws {
    var focused = true
    let (state, engine) = manualState(window) { focused }
    engine.loading = false
    engine.reading = answer("translating", raw: 1, kept: 1, shown: 0)
    state.manual = false
    state.extras.timing["ocr"] = [450, 1]
    state.offline = true
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(lines: [["text": "Test"]]) }
    state.start()
    try await expect("first automatic reading", within: 2) { engine.feeds.count == 1 }
    state.scan = { _, _, _, _, _, _, _ in WindowOCR.Result(timedOut: true) }
    try await expect("automatic deadline", within: 2) { state.lastOutcome.contains("timed out") }
    precondition(engine.count("pause") == 0, "an OCR deadline must not cancel translation")
    let expired = state.lastOutcome
    try await pause(0.2)
    focused = false
    try await pause(0.3)
    precondition(state.lastOutcome == expired, "older results must not hide a timeout")

    let release = DispatchSemaphore(value: 0)
    defer { release.signal() }
    state.scan = { _, _, _, _, _, _, _ in
      _ = release.wait(timeout: .now() + 6)
      return nil
    }
    focused = true
    try await pause(0.7)
    state.stop()
    state.offline = true
    state.start()
    try await pause(0.3)
    precondition(state.status.contains("previous"), "warn about the unfinished scan")
    state.stop()
  }

  /// A page without translatable text leaves nothing to hide, so the next press reads again.
  @MainActor static func checkEmptyReading(_ window: NSWindow) async throws {
    let (state, engine) = manualState(window) { true }
    engine.loading = false
    engine.reading = answer("filtered", raw: 1, kept: 0, shown: 0)
    state.start()
    try await pause(0.3)
    fire(readKey)
    try await expect("first reading", within: 5) { engine.feeds.count == 1 }
    try await pause(0.4)
    fire(readKey)
    try await expect("a press after an empty reading must read again", within: 3) {
      engine.feeds.count == 2
    }
    try await pause(0.4)
    precondition(!state.status.contains("hide"), "nothing to hide: \(state.status)")

    // Text that is still being translated is not an empty page.
    engine.reading = answer("translating", raw: 2, kept: 1, shown: 0)
    fire(readKey)
    try await expect("third reading", within: 5) { engine.feeds.count == 3 }
    try await pause(0.4)
    precondition(state.statusBadge.busy)
    let pauses = engine.count("pause")
    engine.reading = ["unchanged": true]
    fire(readKey)
    try await expect("compared", within: 2) { engine.feeds.count == 4 }
    try await pause(0.2)
    precondition(engine.count("pause") == pauses, "a press does not cancel a translation")
    engine.reading = answer("ready", raw: 2, kept: 1, shown: 1)
    try await expect("late translation", within: 2) { overlay() != nil }
    engine.reading = ["unchanged": true]
    fire(readKey)
    try await expect("the same page is hidden", within: 5) { overlay() == nil }
    state.stop()
  }

  /// Back in the settings, the last outcome is still told apart from the current pause.
  @MainActor static func checkLastOutcome(_ window: NSWindow) async throws {
    var bars: [String: String] = [:]
    for name in ["no reading", "empty", "filtered", "ready", "timeout"] {
      var focused = true
      let (state, engine) = manualState(window) { focused }
      engine.loading = false
      let count = name == "ready" ? 2 : 0
      engine.reading = answer(name, raw: name == "empty" ? 0 : 3, kept: count, shown: count)
      if name == "timeout" { state.extras.timing["ocr"] = [350, 0] }
      state.offline = true
      state.start()
      try await pause(0.3)
      if name != "no reading" {
        fire(readKey)
        // A reading that times out never reaches the engine.
        try await expect("\(name) reading", within: 5) {
          engine.count(name == "timeout" ? "pause" : "feed") == 1
        }
        try await pause(0.3)
      }
      focused = false
      try await expect("\(name) pause", within: 2) { state.status.hasPrefix("Paused") }
      let panel = settings(state)
      bars[name] = try await sessionBar(panel)
      panel.orderOut(nil)
      state.stop()
    }
    precondition(Set(bars.values).count == bars.count, "last outcome not shown: \(bars)")
  }

  /// The whole path on the window of another process, with the real focus and model.
  @MainActor static func checkOtherProcess(_ app: MacState) async throws {
    let process = Process()
    process.executableURL = Bundle.main.executableURL
    process.arguments = [SampleGame.flag]
    let input = Pipe()
    process.standardInput = input
    try process.run()
    defer { process.terminate() }
    let pid = process.processIdentifier
    let state = MacState(engine: app.engine)
    // The sample intentionally runs a second copy of this test executable.
    state.duplicate = { false }
    try await expect("the sample window did not open", within: 10) {
      state.windows = GameWindow.visible().filter { $0.pid == pid && $0.onScreen }
      return !state.windows.isEmpty
    }
    let game = state.windows[0]
    state.selected = game.id
    state.models = app.models
    state.delay = 0
    setShortcuts(state)
    state.offline = true
    let panel = settings(state)
    defer { panel.orderOut(nil) }
    func openSettings(first: Bool = false) async throws {
      panel.makeKeyAndOrderFront(nil)
      // Launch Services can activate the sample again just after the first handoff.
      // Only request focus from our own sample, and wait for the real panel to settle.
      var focusedSince: Date?
      var nextRequest = Date.distantPast
      func settled() -> Bool {
        let front = NSWorkspace.shared.frontmostApplication?.processIdentifier
        if front == getpid() && panel.isMainWindow {
          if let since = focusedSince { return Date().timeIntervalSince(since) >= 0.4 }
          focusedSince = Date()
        } else {
          focusedSince = nil
          if front == pid && Date() >= nextRequest {
            input.fileHandleForWriting.write(Data("settings".utf8))
            nextRequest = Date().addingTimeInterval(0.25)
          }
        }
        return false
      }
      try await expect("settings did not get focus", within: 5, settled)
      if first { state.start() }
      // Loading the model takes seconds, and the sample can come back in front meanwhile.
      try await expect("no pause in the settings: \(state.status)", within: 30) {
        settled() && state.status.hasPrefix("Paused") && overlay() == nil
      }
    }
    // The fixed line is translated in its place, on a panel above the sample.
    let middle = 1 - SampleGame.place.midY / game.frame.height
    func translated() -> Bool {
      let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly], 0) as? [Message] ?? []
      let order = rows.compactMap { $0["kCGWindowNumber"] as? Int }
      guard let card = overlay().flatMap({ order.firstIndex(of: $0.windowNumber) }),
        let source = order.firstIndex(of: Int(game.id)), card < source
      else { return false }
      return shown().contains {
        guard let box = $0["box"] as? [Double], let text = $0["text"] as? String else {
          return false
        }
        return abs(box[1] + box[3] / 2 - middle) < 0.05 && !["", SampleGame.text].contains(text)
      }
    }
    func openSample() async throws {
      guard let sample = NSRunningApplication(processIdentifier: pid) else { preconditionFailure() }
      NSApp.yieldActivation(to: sample)
      sample.activate(from: .current)
      try await expect("the sample did not get the focus", within: 5) {
        NSWorkspace.shared.frontmostApplication?.processIdentifier == pid
      }
      try await expect("no translation over the sample: \(state.status)", within: 30, translated)
    }

    try await openSettings(first: true)
    // Vision may take long enough for the settings window to lose focus.
    // The modal picker requires a main window throughout the three edits.
    try await openSettings()
    checkCropPicker(game)
    let before = try await sessionBar(panel)
    try await openSample()
    try await openSettings()
    let after = try await sessionBar(panel)
    precondition(after != before, "last outcome not shown in the settings: \(after)")
    try await openSample()
    state.stop()
    precondition(!state.active && overlay() == nil, "stopped")

    // A letterboxed video with player controls and a counter outside the chosen area.
    state.area = CGRect(x: 0.1, y: 0.34, width: 0.8, height: 0.36)
    state.band = "custom"
    state.offline = true
    state.start()
    try await openSample()
    input.fileHandleForWriting.write(Data("blank".utf8))
    try await expect("empty video must clear the overlay", within: 10) {
      state.lastOutcome.contains("No text detected") && overlay() == nil
    }
    input.fileHandleForWriting.write(Data("resize".utf8))
    try await expect("video resize and toolbar exclusion", within: 15) {
      translated() && shown().count == 1 && overlay()?.frame.width == 750
    }
    state.stop()
    precondition(overlay() == nil)
  }
}
