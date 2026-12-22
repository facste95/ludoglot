import SwiftUI

@main struct Check {
  @MainActor static func main() async throws {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let state = MacState()
    state.open()
    defer { state.engine.quit() }
    try await Task.sleep(nanoseconds: 500_000_000)
    print(
      "model count", state.models.count, "destinations", state.languages.count, "permission",
      state.permission, "windows", state.windows.count)
    precondition(
      state.models.filter { $0.id != "gemma-vision" }.count == 3 && state.languages.count == 10)
    state.translation.provider = "gemini"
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
    state.extras.display = "adaptive"
    state.graphics.provider = "claude-code"
    state.graphics.model = "sonnet"
    state.imageConsent = true
    state.graphics.model = "opus"
    precondition(!state.imageConsent && state.graphics.valid)
    state.graphics.provider = "local"
    precondition(state.graphics.model == "gemma4-e2b" && state.required.contains("gemma-vision"))
    state.graphics.provider = "off"
    state.analysis.provider = "off"
    state.translation.provider = "local"
    let pages = TextPages.split(String(repeating: "A short line ", count: 120))
    precondition(pages.count > 2 && pages.allSatisfy { $0.count <= 400 })
    let rect = NSRect(x: 120, y: 180, width: 840, height: 660)
    let window = NSWindow(
      contentRect: rect, styleMask: [.titled, .closable, .resizable], backing: .buffered,
      defer: false)
    window.contentView = NSHostingView(rootView: SettingsView(state: state))
    window.orderFrontRegardless()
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
    for line in ["Open the gate.", "Bring me 14 keys."] {
      label.stringValue = line
      window.display()
      try await Task.sleep(nanoseconds: 300_000_000)
      var translated = ""
      for _ in 0..<12 {
        let reading = await Task.detached { WindowOCR.read(mock, band: "bottom") }.value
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
      precondition(info?.png?.hasPrefix("iVBOR") == true && info?.box.count == 4)
      state.overlay.show(
        translated, on: rect, position: "top",
        style: [
          "box": [0.05, 0.65, 0.9, 0.3], "confidence": 0.95, "font": "serif", "color": "#ffffff",
          "background": "#141416",
        ], band: "whole", mode: "replace")
      state.overlay.show(translated, on: rect, position: "top")
      try await Task.sleep(nanoseconds: 200_000_000)
      state.overlay.hide()
      _ = await rpc("pause")
    }
    _ = await rpc("stop")
    window.orderOut(nil)
    print("STOP OK")
  }
}
