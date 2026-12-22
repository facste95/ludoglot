import AppKit
import Carbon
import Vision

struct GameWindow: Identifiable {
  let id: CGWindowID
  let pid: pid_t
  let owner: String
  let title: String
  let frame: CGRect
  let bundle: String
  var onScreen = true
  var label: String { title.isEmpty ? owner : "\(owner) · \(title)" }
  var blocked: Bool {
    let name = (label + bundle).lowercased().filter { $0.isLetter || $0.isNumber }
    let unknown = title.isEmpty && (name.contains("pathofexile") || name.contains("wine"))
    return unknown || name.contains("pathofexile2") || name.contains("2694490")
      || (label + " " + bundle).range(of: #"(?i)\bpoe\s*2(?!\d)"#, options: .regularExpression)
        != nil
  }
  var automatic: String {
    if bundle.hasPrefix("com.valvesoftware.steam.")
      && Int(bundle.split(separator: ".").last.map(String.init) ?? "") != nil
    {
      return bundle
    }
    if owner.localizedCaseInsensitiveContains("Disco Elysium")
      || bundle.lowercased().contains("discoelysium")
    {
      return "steam:632470"
    }
    if owner == "Godot" && title.hasPrefix("Vespro") { return "game:Vespro" }
    return ""
  }
  static func front(pid: pid_t) -> CGWindowID? {
    guard
      let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], 0)
        as? [[String: Any]]
    else { return nil }
    return rows.first {
      $0["kCGWindowOwnerPID"] as? pid_t == pid && $0["kCGWindowLayer"] as? Int == 0
    }?["kCGWindowNumber"] as? UInt32
  }
  static func visible() -> [GameWindow] {
    let rows =
      CGWindowListCopyWindowInfo([.optionAll, .excludeDesktopElements], 0)
      as? [[String: Any]] ?? []
    return rows.compactMap { row -> GameWindow? in
      guard row["kCGWindowLayer"] as? Int == 0,
        let id = row["kCGWindowNumber"] as? UInt32,
        let pid = row["kCGWindowOwnerPID"] as? pid_t, pid != getpid(),
        let owner = row["kCGWindowOwnerName"] as? String,
        let bounds = row["kCGWindowBounds"] as? [String: CGFloat],
        let x = bounds["X"], let y = bounds["Y"],
        let w = bounds["Width"], let h = bounds["Height"], w > 220, h > 110
      else { return nil }
      guard let app = NSRunningApplication(processIdentifier: pid) else { return nil }
      let visible = row["kCGWindowIsOnscreen"] as? Bool == true
      let title = row["kCGWindowName"] as? String ?? ""
      if !visible && (app.activationPolicy != .regular || title.isEmpty) { return nil }
      let bundle = app.bundleIdentifier ?? ""
      let item = GameWindow(
        id: id, pid: pid, owner: owner, title: row["kCGWindowName"] as? String ?? "",
        frame: CGRect(x: x, y: y, width: w, height: h), bundle: bundle, onScreen: visible)
      return item.blocked ? nil : item
    }
  }
}

enum WindowOCR {
  static func read(_ window: GameWindow, band: String) -> String? {
    autoreleasepool {
      guard let image = selectedFrame(window.id) else { return nil }
      let height = image.height
      let part = height / 3
      let offset = ["top": 0, "middle": part, "bottom": height - part]
      let bounds = CGRect(
        x: 0, y: offset[band] ?? 0, width: image.width, height: band == "whole" ? height : part)
      guard let area = image.cropping(to: bounds) else { return nil }
      let request = VNRecognizeTextRequest()
      request.recognitionLevel = .accurate
      request.recognitionLanguages = ["en-US"]
      request.usesLanguageCorrection = true
      do { try VNImageRequestHandler(cgImage: area).perform([request]) } catch { return nil }
      return (request.results ?? []).compactMap { row in
        guard let hit = row.topCandidates(1).first, hit.confidence >= 0.7 else { return nil }
        return hit.string
      }.joined(separator: " ")
    }
  }
}

@MainActor final class SubtitlePanel {
  private let panel = NSPanel(
    contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
    backing: .buffered, defer: false)
  private let field = NSTextField(wrappingLabelWithString: "")
  init() {
    panel.level = .floating
    panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
    panel.ignoresMouseEvents = true
    panel.isOpaque = false
    panel.backgroundColor = .clear
    panel.hasShadow = true
    panel.sharingType = .none
    let box = NSView()
    box.wantsLayer = true
    box.layer?.cornerRadius = 13
    box.layer?.backgroundColor = NSColor(calibratedWhite: 0.065, alpha: 0.94).cgColor
    panel.contentView = box
    field.textColor = .white
    field.alignment = .center
    field.maximumNumberOfLines = 0
    box.addSubview(field)
  }
  func hide() {
    panel.orderOut(nil)
    field.stringValue = ""
  }
  func show(_ text: String, on frame: CGRect, position: String) {
    guard !text.isEmpty, let main = NSScreen.screens.first else {
      hide()
      return
    }
    let width = min(970, frame.width * 0.84)
    field.font = NSFont.systemFont(ofSize: max(16, min(25, frame.width / 49)), weight: .semibold)
    field.stringValue = text
    let available = NSSize(width: width - 36, height: 10000)
    let size = field.cell?.cellSize(forBounds: NSRect(origin: .zero, size: available)) ?? available
    let height = min(ceil(size.height) + 26, frame.height * 0.68)
    let bottom = main.frame.maxY - frame.maxY
    let inset = frame.height * 0.08
    let y = bottom + (position == "top" ? frame.height - height - inset : inset)
    panel.setFrame(
      NSRect(x: frame.midX - width / 2, y: y, width: width, height: height), display: true)
    field.frame = NSRect(x: 18, y: 13, width: width - 36, height: height - 26)
    panel.orderFrontRegardless()
  }
}

final class Shortcut {
  private var reference: EventHotKeyRef?
  private var handler: EventHandlerRef?
  private let action: () -> Void
  var registered: Bool { reference != nil }
  init(_ action: @escaping () -> Void) {
    self.action = action
    var type = EventTypeSpec(
      eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
    let status = InstallEventHandler(
      GetApplicationEventTarget(),
      { _, event, data in
        guard let data, let event else { return OSStatus(eventNotHandledErr) }
        var key = EventHotKeyID()
        GetEventParameter(
          event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
          nil, MemoryLayout<EventHotKeyID>.size, nil, &key)
        guard key.signature == 0x5447_4D43 else { return OSStatus(eventNotHandledErr) }
        Unmanaged<Shortcut>.fromOpaque(data).takeUnretainedValue().action()
        return noErr
      }, 1, &type, Unmanaged.passUnretained(self).toOpaque(), &handler)
    guard status == noErr else { return }
    RegisterEventHotKey(
      UInt32(kVK_ANSI_T), UInt32(controlKey | optionKey),
      EventHotKeyID(signature: 0x5447_4D43, id: 1), GetApplicationEventTarget(), 0, &reference)
  }
  deinit {
    if let reference { UnregisterEventHotKey(reference) }
    if let handler { RemoveEventHandler(handler) }
  }
}
