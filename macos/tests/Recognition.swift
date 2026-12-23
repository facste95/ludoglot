import AppKit
import Vision

extension Check {
  static func checkReaderChoice() {
    let box = CGRect(x: 0.1, y: 0.2, width: 0.4, height: 0.25)
    let fast = WindowOCR.recognize(timeout: 2) { request in
      precondition(
        request.recognitionLevel == .fast, "Do not block game text on a cold accurate request")
      return [("LOAD GAME", 0.5, box), ("NOISE", 0.49, box)]
    }
    precondition(
      fast?.text == "LOAD GAME" && fast?.lines.count == 1 && fast?.box == [0.1, 0.55, 0.4, 0.25])
    let small = WindowOCR.recognize(timeout: 2, accurate: true) { request in
      precondition(request.recognitionLevel == .accurate)
      return [("Small print", 0.8, box), ("Noise", 0.5, box)]
    }
    precondition(small?.text == "Small print")
    let expired = WindowOCR.recognize(timeout: 1) { _ in
      Thread.sleep(forTimeInterval: 1.05)
      return [("Late result", 1, box)]
    }
    precondition(expired?.timedOut == true)
  }

  @MainActor static func checkDenseMenu() async throws {
    // A dense help page next to a narrow menu. The fast Vision reader often
    // returns a score of exactly 0.5 even for clearly legible menu buttons.
    let size = CGSize(width: 1120, height: 680)
    let window = NSWindow(
      contentRect: CGRect(origin: .zero, size: size), styleMask: [.borderless], backing: .buffered,
      defer: false)
    window.backgroundColor = NSColor(srgbRed: 0.06, green: 0.08, blue: 0.10, alpha: 1)
    func label(_ word: String, _ x: CGFloat, _ top: CGFloat, _ font: NSFont) {
      let label = NSTextField(labelWithString: word)
      label.textColor = .white
      label.font = font
      label.sizeToFit()
      label.setFrameOrigin(NSPoint(x: x, y: size.height - top - label.frame.height))
      window.contentView?.addSubview(label)
    }
    let buttons = ["CONTINUE", "LOAD GAME", "OPTIONS", "MAIN MENU"]
    for (i, title) in buttons.enumerated() {
      label(title, 60, 158 + CGFloat(i) * 62, .systemFont(ofSize: 31, weight: .light))
    }
    for i in 0..<18 {
      label("Controls for item \(i+1)", 388, 50 + CGFloat(i) * 32, .systemFont(ofSize: 15))
      label(
        "Read the instructions for task \(i+1).", 720, 50 + CGFloat(i) * 32,
        NSFont(name: "Georgia", size: 16)!)
    }
    window.center()
    window.orderFrontRegardless()
    defer { window.orderOut(nil) }
    try await pause(0.25)
    let game = GameWindow(
      id: CGWindowID(window.windowNumber), pid: getpid(), owner: "Test", title: "",
      frame: window.frame, bundle: "Test")
    for band in ["whole", "custom"] {
      let crop = CGRect(x: 0.025, y: 0.2, width: 0.29, height: 0.44)
      let start = Date()
      let result = await Task.detached(priority: .userInitiated) {
        WindowOCR.scan(game, band: band, picture: false, timeout: 3, area: crop)
      }.value
      guard let result, !result.timedOut else { preconditionFailure("Dense menu timed out") }
      print("Dense", band, result.lines.count, Date().timeIntervalSince(start))
      for button in buttons {
        precondition(result.lines.contains { $0["text"] as? String == button }, button)
      }
      precondition(
        (band == "whole" && result.lines.count >= 30)
          || (band == "custom" && result.lines.count == buttons.count))
      guard let line = result.lines.first(where: { $0["text"] as? String == "LOAD GAME" }),
        let box = line["box"] as? [Double]
      else { preconditionFailure("Missing position") }
      let top = band == "whole" ? box[1] : crop.minY + box[1] * crop.height
      precondition(abs(top - 220 / size.height) < 0.04 && result.png == nil)
    }
  }
}
