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
      || (label + " " + bundle).range(of: #"(?i)\bpoe[\s_-]*2(?!\d)"#, options: .regularExpression)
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
      guard let bounds = $0["kCGWindowBounds"] as? [String: CGFloat] else { return false }
      return $0["kCGWindowOwnerPID"] as? pid_t == pid && $0["kCGWindowLayer"] as? Int == 0
        && (bounds["Width"] ?? 0) > 220 && (bounds["Height"] ?? 0) > 110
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
    scan(window, band: band, picture: false, timeout: 60)?.text
  }
  struct Result {
    var text = ""
    var box: [Double] = []
    var png: String?
    var timedOut = false
  }
  static func scan(_ window: GameWindow, band: String, picture: Bool, timeout: Int) -> Result? {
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
      let started = ProcessInfo.processInfo.systemUptime
      let timer = DispatchWorkItem { request.cancel() }
      DispatchQueue.global().asyncAfter(deadline: .now() + Double(timeout), execute: timer)
      defer { timer.cancel() }
      do { try VNImageRequestHandler(cgImage: area).perform([request]) } catch {
        return ProcessInfo.processInfo.systemUptime - started >= Double(timeout) - 0.02
          ? Result(timedOut: true) : nil
      }
      if ProcessInfo.processInfo.systemUptime - started > Double(timeout) {
        return Result(timedOut: true)
      }
      var result = Result()
      var frame = CGRect.null
      for row in request.results ?? [] {
        guard let hit = row.topCandidates(1).first, hit.confidence >= 0.7 else { continue }
        frame = frame.union(row.boundingBox)
        result.text += (result.text.isEmpty ? "" : " ") + hit.string
      }
      if !frame.isNull {
        result.box = [frame.minX, 1 - frame.maxY, frame.width, frame.height]
      }
      if picture {
        let scale = min(1, 900.0 / Double(max(area.width, area.height)))
        let w = max(1, Int(Double(area.width) * scale))
        let h = max(1, Int(Double(area.height) * scale))
        if let ctx = CGContext(
          data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
          space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
        {
          ctx.draw(area, in: CGRect(x: 0, y: 0, width: w, height: h))
          if let img = ctx.makeImage(),
            let png = NSBitmapImageRep(cgImage: img).representation(using: .png, properties: [:])
          {
            result.png = png.base64EncodedString()
          }
        }
      }
      return result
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
  func show(
    _ text: String, on frame: CGRect, position: String, style: Message? = nil,
    band: String = "whole", mode: String = "classic"
  ) {
    guard !text.isEmpty, let main = NSScreen.screens.first else {
      hide()
      return
    }
    field.textColor = .white
    field.alignment = .center
    panel.contentView?.layer?.backgroundColor = NSColor(calibratedWhite: 0.065, alpha: 0.94).cgColor
    if mode != "classic", let style, apply(text, style, frame, band, main, mode) { return }
    if mode == "replace", let style, apply(text, style, frame, band, main, "adaptive") { return }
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
  private func apply(
    _ text: String, _ style: Message, _ window: CGRect, _ band: String, _ screen: NSScreen,
    _ mode: String
  ) -> Bool {
    guard let box = style["box"] as? [CGFloat], box.count == 4 else { return false }
    let zone = band == "whole" ? window.height : window.height / 3
    let offset = band == "bottom" ? 2 * zone : band == "middle" ? zone : 0
    let size = max(15, min(34, (style["size"] as? CGFloat ?? 24) * window.height / 800))
    let base = NSFont.systemFont(ofSize: size, weight: .medium)
    let design: NSFontDescriptor.SystemDesign =
      style["font"] as? String == "serif"
      ? .serif : style["font"] as? String == "mono" ? .monospaced : .default
    let font =
      NSFont(descriptor: base.fontDescriptor.withDesign(design) ?? base.fontDescriptor, size: size)
      ?? base
    let w = window.width * box[2]
    let h = zone * box[3]
    let replace = mode == "replace" && (style["confidence"] as? Double ?? 0) >= 0.9
    let width = replace ? w : min(window.width * 0.9, max(340, w))
    let inner = width - (replace ? 6 : 24)
    guard inner > 100 else { return false }
    let bounds = (text as NSString).boundingRect(
      with: NSSize(width: inner, height: 10000),
      options: [.usesLineFragmentOrigin, .usesFontLeading], attributes: [.font: font])
    let height = replace ? h : ceil(bounds.height) + 24
    guard height < window.height * 0.65, height >= ceil(bounds.height) + 8,
      bounds.width <= inner + 1
    else { return false }
    let x =
      window.minX
      + min(window.width - width, max(0, window.width * (box[0] + box[2] / 2) - width / 2))
    let top = offset + box[1] * zone
    let y = replace ? top : (top > height + 10 ? top - height - 6 : top + h + 6)
    guard y >= 0, y + height <= window.height else { return false }
    func color(_ key: String, _ fallback: NSColor) -> NSColor {
      guard let hex = style[key] as? String, let v = UInt32(hex.dropFirst(), radix: 16) else {
        return fallback.usingColorSpace(.sRGB) ?? NSColor(srgbRed: 0, green: 0, blue: 0, alpha: 1)
      }
      return NSColor(
        srgbRed: CGFloat(v >> 16) / 255, green: CGFloat((v >> 8) & 255) / 255,
        blue: CGFloat(v & 255) / 255, alpha: 1)
    }
    let bg = color("background", .black)
    let fg = color("color", .white)
    field.textColor =
      abs(fg.brightnessComponent - bg.brightnessComponent) > 0.42
      ? fg : (bg.brightnessComponent > 0.52 ? .black : .white)
    field.alignment =
      style["align"] as? String == "right"
      ? .right : style["align"] as? String == "left" ? .left : .center
    field.font = font
    field.stringValue = text
    panel.contentView?.layer?.backgroundColor = bg.cgColor
    panel.setFrame(
      NSRect(x: x, y: screen.frame.maxY - window.minY - y - height, width: width, height: height),
      display: true)
    field.frame = NSRect(x: replace ? 3 : 12, y: 4, width: inner, height: height - 8)
    panel.orderFrontRegardless()
    return true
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
