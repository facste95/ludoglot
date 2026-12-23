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
  struct Result {
    var text = ""
    var box: [Double] = []
    var lines: [Message] = []
    /// A small copy of the area that was read. It is encoded only if the engine asks for it.
    var picture: CGImage?
    var timedOut = false
  }
  typealias Candidate = (text: String, confidence: Float, box: CGRect)

  static func recognize(
    timeout: Int, accurate: Bool = false,
    perform: (VNRecognizeTextRequest) throws -> [Candidate]
  ) -> Result? {
    // Starting the accurate recognizer can also block fast requests in the same process.
    // Use only one recognizer per frame. Fast assigns 0.5 even to clear game controls.
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = accurate ? .accurate : .fast
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = true
    let end = ProcessInfo.processInfo.systemUptime + Double(timeout)
    let timer = DispatchWorkItem { request.cancel() }
    DispatchQueue.global().asyncAfter(deadline: .now() + Double(timeout), execute: timer)
    defer { timer.cancel() }
    do {
      let hits = try perform(request)
      guard ProcessInfo.processInfo.systemUptime <= end else { return Result(timedOut: true) }
      return result(hits, threshold: accurate ? 0.7 : 0.5)
    } catch {
      return ProcessInfo.processInfo.systemUptime >= end - 0.02 ? Result(timedOut: true) : nil
    }
  }

  static func png(_ image: CGImage) -> String? {
    NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?
      .base64EncodedString()
  }

  /// Loads the accurate recognizer, which can take many seconds the first time on a Mac.
  static func warm() {
    let size = CGSize(width: 320, height: 60)
    guard
      let context = CGContext(
        data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8,
        bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
        bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { return }
    context.setFillColor(.white)
    context.fill(CGRect(origin: .zero, size: size))
    context.textPosition = CGPoint(x: 20, y: 20)
    CTLineDraw(
      CTLineCreateWithAttributedString(
        NSAttributedString(
          string: "Open the gate", attributes: [.font: NSFont.systemFont(ofSize: 28)])), context)
    guard let image = context.makeImage() else { return }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["en-US"]
    try? VNImageRequestHandler(cgImage: image).perform([request])
  }

  private static func result(_ hits: [Candidate], threshold: Float) -> Result {
    var result = Result()
    var frame = CGRect.null
    for hit in hits where hit.confidence >= threshold {
      let b = hit.box.intersection(Selection.unit)
      guard !b.isEmpty else { continue }
      result.lines.append([
        "text": hit.text, "box": [b.minX, 1 - b.maxY, b.width, b.height] as [Double],
      ])
      frame = frame.union(b)
      result.text += (result.text.isEmpty ? "" : " ") + hit.text
    }
    if !frame.isNull {
      result.box = [frame.minX, 1 - frame.maxY, frame.width, frame.height]
    }
    return result
  }

  // Keep just one flat colour per row. The pixels never leave this scan.
  private static func backgrounds(_ image: CGImage, lines: inout [Message]) {
    guard !lines.isEmpty else { return }
    let w = image.width, h = image.height
    let bounds = CGRect(x: 0, y: 0, width: w, height: h)
    guard let ctx = CGContext(
      data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
      space: CGColorSpace(name: CGColorSpace.sRGB)!,
      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue),
      let pixels = ctx.data?.assumingMemoryBound(to: UInt8.self)
    else { return }
    defer { withExtendedLifetime(ctx) {} }
    ctx.draw(image, in: bounds)
    let rows = lines.map { line -> CGRect in
      guard let b = line["box"] as? [Double] else { return .zero }
      return CGRect(x: b[0], y: b[1], width: b[2], height: b[3]).scaled(to: bounds.size)
    }
    for i in lines.indices.prefix(96) {
      let row = rows[i]
      // Vision sometimes excludes antialiased edge pixels. Reserve a small margin
      // only inside the selected crop and only if both neighbouring rows have room.
      let mask = row.insetBy(dx: -2, dy: -2).intersection(bounds)
      if !rows.enumerated().contains(where: {
        $0.offset != i && $0.element.insetBy(dx: -2, dy: -2).intersects(mask)
      }) {
        lines[i]["box"] = [
          mask.minX / bounds.width, mask.minY / bounds.height,
          mask.width / bounds.width, mask.height / bounds.height,
        ] as [Double]
      }
      var samples: [Int] = []
      for k in 1...7 {
        let x = min(w - 1, max(0, Int(row.minX + row.width * CGFloat(k) / 8)))
        for y in [Int(mask.minY), Int(mask.maxY) - 1] where y >= 0 && y < h {
          samples.append(4 * (y * w + x))
        }
      }
      guard !samples.isEmpty else { continue }
      func median(_ channel: Int) -> Int {
        let values = samples.map { pixels[$0 + channel] }.sorted()
        return Int(values[values.count / 2])
      }
      lines[i]["background"] = String(
        format: "#%02x%02x%02x", median(0), median(1), median(2))
    }
  }

  static func scan(
    _ window: GameWindow, band: String, picture: Bool, timeout: Int, area: CGRect = Selection.unit,
    accurate: Bool = false
  ) -> Result? {
    autoreleasepool {
      guard let image = selectedFrame(window.id) else { return nil }
      let height = image.height
      let part = height / 3
      let offset = ["top": 0, "middle": part, "bottom": height - part]
      var bounds = CGRect(
        x: 0, y: offset[band] ?? 0, width: image.width, height: band == "whole" ? height : part)
      if band == "custom" {
        guard Selection.unit.contains(area), !area.isEmpty else { return nil }
        let scaled = area.scaled(to: CGSize(width: image.width, height: image.height))
        bounds = CGRect(
          x: ceil(scaled.minX), y: ceil(scaled.minY),
          width: floor(scaled.maxX) - ceil(scaled.minX),
          height: floor(scaled.maxY) - ceil(scaled.minY))
        guard bounds.width > 0, bounds.height > 0 else { return nil }
      }
      guard let area = image.cropping(to: bounds) else { return nil }
      guard
        var result = recognize(
          timeout: timeout, accurate: accurate,
          perform: { request in
            try VNImageRequestHandler(cgImage: area).perform([request])
            return (request.results ?? []).compactMap { row -> Candidate? in
              guard let hit = row.topCandidates(1).first else { return nil }
              return (hit.string, hit.confidence, row.boundingBox)
            }
          })
      else { return nil }
      if result.timedOut { return result }
      backgrounds(area, lines: &result.lines)
      if picture {
        let scale = min(1, 900.0 / Double(max(area.width, area.height)))
        let w = max(1, Int(Double(area.width) * scale))
        let h = max(1, Int(Double(area.height) * scale))
        if let ctx = CGContext(
          data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
          space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
        {
          ctx.draw(area, in: CGRect(x: 0, y: 0, width: w, height: h))
          result.picture = ctx.makeImage()
        }
      }
      return result
    }
  }
}

/// The letters used together with Control and Option.
enum HotKey: String, CaseIterable, Identifiable {
  case t, r, g, y
  static let reading: [HotKey] = [.r, .g, .y]
  static let modifiers = UInt32(controlKey | optionKey)

  var id: Self { self }
  var label: String { "⌃⌥" + rawValue.uppercased() }
  var code: UInt32 {
    switch self {
    case .t: UInt32(kVK_ANSI_T)
    case .r: UInt32(kVK_ANSI_R)
    case .g: UInt32(kVK_ANSI_G)
    case .y: UInt32(kVK_ANSI_Y)
    }
  }
  /// Registering a combination does not fail when macOS itself already uses it.
  var usedBySystem: Bool {
    var list: Unmanaged<CFArray>?
    guard CopySymbolicHotKeys(&list) == noErr,
      let rows = list?.takeRetainedValue() as? [[String: Any]]
    else { return false }
    return rows.contains {
      $0[kHISymbolicHotKeyEnabled] as? Bool == true
        && $0[kHISymbolicHotKeyCode] as? UInt32 == code
        && $0[kHISymbolicHotKeyModifiers] as? UInt32 == Self.modifiers
    }
  }
}

final class Shortcut {
  static let signature: OSType = 0x5447_4D43
  private let key: HotKey
  private var reference: EventHotKeyRef?
  private var handler: EventHandlerRef?
  private let action: () -> Void
  var registered: Bool { reference != nil }
  /// An exclusive shortcut is refused when macOS or another exclusive shortcut has the combination.
  /// No public API reveals the apps that share it without exclusivity.
  init(_ key: HotKey, exclusive: Bool = false, _ action: @escaping () -> Void) {
    self.key = key
    self.action = action
    if exclusive && key.usedBySystem { return }
    var type = EventTypeSpec(
      eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
    let status = InstallEventHandler(
      GetApplicationEventTarget(),
      { _, event, data in
        guard let data, let event else { return OSStatus(eventNotHandledErr) }
        var pressed = EventHotKeyID()
        GetEventParameter(
          event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
          nil, MemoryLayout<EventHotKeyID>.size, nil, &pressed)
        let shortcut = Unmanaged<Shortcut>.fromOpaque(data).takeUnretainedValue()
        guard pressed.signature == Shortcut.signature, pressed.id == shortcut.key.code else {
          return OSStatus(eventNotHandledErr)
        }
        shortcut.action()
        return noErr
      }, 1, &type, Unmanaged.passUnretained(self).toOpaque(), &handler)
    guard status == noErr else { return }
    RegisterEventHotKey(
      key.code, HotKey.modifiers, EventHotKeyID(signature: Self.signature, id: key.code),
      GetApplicationEventTarget(), OptionBits(exclusive ? kEventHotKeyExclusive : 0), &reference)
  }
  deinit {
    if let reference { UnregisterEventHotKey(reference) }
    if let handler { RemoveEventHandler(handler) }
  }
}
