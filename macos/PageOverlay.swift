import AppKit

@MainActor final class TranslationCanvas: NSView {
  override var isFlipped: Bool { true }
  private var started = ProcessInfo.processInfo.systemUptime
  private var hasPages = false
  private var lastPage = 0
  var blocks: [Message] = [] {
    didSet {
      if NSArray(array: oldValue).isEqual(to: blocks) {
        let page = Int((ProcessInfo.processInfo.systemUptime - started) / 3.5)
        if hasPages && page != lastPage { needsDisplay = true }
        return
      }
      // Polling the same reading must not restart the first page of a long label.
      if oldValue.compactMap({ $0["text"] as? String }) != blocks.compactMap({ $0["text"] as? String }) {
        started = ProcessInfo.processInfo.systemUptime
      }
      needsDisplay = true
    }
  }
  private let fallback = NSColor(srgbRed: 0.05, green: 0.07, blue: 0.1, alpha: 1)

  private func color(_ value: Any?, _ defaultColor: NSColor) -> NSColor {
    guard let hex = value as? String, hex.count == 7, let n = UInt32(hex.dropFirst(), radix: 16)
    else { return defaultColor }
    return NSColor(
      srgbRed: CGFloat(n >> 16) / 255, green: CGFloat((n >> 8) & 255) / 255,
      blue: CGFloat(n & 255) / 255, alpha: 1)
  }

  override func draw(_ dirtyRect: NSRect) {
    hasPages = false
    lastPage = Int((ProcessInfo.processInfo.systemUptime - started) / 3.5)
    NSColor.clear.setFill()
    dirtyRect.fill(using: .copy)
    let zones = blocks.map { block -> CGRect in
      guard let b = block["box"] as? [Double], b.count == 4 else { return .zero }
      return CGRect(x: b[0], y: b[1], width: b[2], height: b[3]).scaled(to: bounds.size)
        .intersection(bounds)
    }
    for (block, zone) in zip(blocks, zones) where !zone.isEmpty {
      guard let text = block["text"] as? String, !text.isEmpty else { continue }
      var style = block["style"] as? Message ?? [:]
      if style["align"] == nil {
        style["align"] = Self.columnAlignment(zone, in: zones)
      }
      let rows = block["rows"] as? Int ?? 1
      let line = (block["line"] as? Double).map { $0 * bounds.height }
      let room = (block["room"] as? Double ?? 0) * bounds.height
      drawLabel(
        text, style: style, in: zone, line: line ?? zone.height / CGFloat(rows), rows: rows,
        room: min(max(zone.height, room), bounds.maxY - zone.minY))
    }
  }

  // A repeated edge is a better guide than the centre of each individual OCR box.
  static func columnAlignment(_ row: CGRect, in zones: [CGRect]) -> String? {
    func matches(_ edge: KeyPath<CGRect, CGFloat>) -> Int {
      zones.filter { abs($0[keyPath: edge] - row[keyPath: edge]) <= 3 }.count
    }
    let left = matches(\.minX), right = matches(\.maxX), center = matches(\.midX)
    if left >= 3 && left > max(right, center) { return "left" }
    if right >= 3 && right > max(left, center) { return "right" }
    return nil
  }

  static let minimumSize: CGFloat = 10

  struct Fit {
    var size: CGFloat
    var height: CGFloat
    /// The parts of the text to show in turn. More than one only without any room left.
    var pages: [NSRange]
  }

  /// Uses the size of the original text, then the free space below it, and only then smaller text.
  static func fit(
    _ text: String, wanted: CGFloat, width: CGFloat, height: CGFloat, room: CGFloat, rows: Int,
    font: (CGFloat) -> NSFont
  ) -> Fit {
    let whole = NSRange(location: 0, length: (text as NSString).length)
    let words = text.split(whereSeparator: \.isWhitespace).map(String.init)
    // A menu entry looks better slightly smaller than on two lines.
    let growing = rows > 1 ? wanted : wanted * 0.75
    var size = wanted
    while true {
      let face: [NSAttributedString.Key: Any] = [.font: font(size)]
      let needed = NSAttributedString(string: text, attributes: face).boundingRect(
        with: CGSize(width: width, height: .greatestFiniteMagnitude),
        options: [.usesLineFragmentOrigin, .usesFontLeading]
      ).height
      let broken = words.contains { ($0 as NSString).size(withAttributes: face).width > width }
      if !broken {
        // The box of the original row can be tighter than the height of a font.
        if needed <= height * (rows > 1 ? 1.02 : 1.3) {
          return Fit(size: size, height: height, pages: [whole])
        }
        if size <= growing && needed <= room {
          return Fit(size: size, height: needed, pages: [whole])
        }
      }
      guard size > minimumSize else {
        let pages = needed <= room ? [whole] : split(text, face, width: width, height: room)
        return Fit(size: size, height: min(room, max(height, needed)), pages: pages)
      }
      size = max(minimumSize, size * 0.94)
    }
  }

  private static func split(
    _ text: String, _ face: [NSAttributedString.Key: Any], width: CGFloat, height: CGFloat
  ) -> [NSRange] {
    let content = NSAttributedString(string: text, attributes: face)
    let setter = CTFramesetterCreateWithAttributedString(content)
    var pages: [NSRange] = []
    var offset = 0
    while offset < content.length {
      var part = CFRange()
      _ = CTFramesetterSuggestFrameSizeWithConstraints(
        setter, CFRange(location: offset, length: 0), nil, CGSize(width: width, height: height),
        &part)
      let next = NSRange(location: offset, length: part.length)
      // Always advance by at least one whole character, even in a space too small for a line.
      pages.append(
        part.length > 0
          ? next : (text as NSString).rangeOfComposedCharacterSequence(at: offset))
      offset = NSMaxRange(pages[pages.count - 1])
    }
    return pages
  }

  private func drawLabel(
    _ text: String, style: Message, in zone: CGRect, line: CGFloat, rows: Int, room: CGFloat
  ) {
    let bg = color(style["background"], fallback)
    let fg = color(style["color"], NSColor(srgbRed: 1, green: 1, blue: 1, alpha: 1))
    func light(_ color: NSColor) -> CGFloat {
      0.299 * color.redComponent + 0.587 * color.greenComponent + 0.114 * color.blueComponent
    }
    let readable = style["customInk"] as? Bool == true || abs(light(fg) - light(bg)) > 0.42
    let ink = readable ? fg : light(bg) > 0.52 ? NSColor.black : NSColor.white
    let design: NSFontDescriptor.SystemDesign =
      style["font"] as? String == "serif"
      ? .serif : style["font"] as? String == "mono" ? .monospaced : .default
    func font(_ size: CGFloat) -> NSFont {
      let font = NSFont.systemFont(ofSize: size, weight: .medium)
      return NSFont(
        descriptor: font.fontDescriptor.withDesign(design) ?? font.fontDescriptor, size: size)
        ?? font
    }
    // A chosen size refers to a surface 800 points high.
    let chosen = (style["size"] as? NSNumber).map { CGFloat($0.doubleValue) * bounds.height / 800 }
    let wanted = max(Self.minimumSize, chosen ?? min(60, line * 0.82))
    let width = max(1, zone.width - 4)
    let fit = Self.fit(
      text, wanted: wanted, width: width, height: zone.height, room: room, rows: rows, font: font)
    if fit.pages.count > 1 { hasPages = true }
    let page = (text as NSString).substring(with: fit.pages[lastPage % fit.pages.count])

    let paragraph = NSMutableParagraphStyle()
    switch style["align"] as? String ?? (rows == 1 ? "center" : "left") {
    case "right": paragraph.alignment = .right
    case "center": paragraph.alignment = .center
    default: paragraph.alignment = .left
    }
    let content = NSAttributedString(
      string: page,
      attributes: [
        .font: font(fit.size), .foregroundColor: ink, .paragraphStyle: paragraph,
      ])
    let options: NSString.DrawingOptions = [.usesLineFragmentOrigin, .usesFontLeading]
    let needed = content.boundingRect(
      with: CGSize(width: width, height: .greatestFiniteMagnitude), options: options
    ).height
    let area = CGRect(x: zone.minX, y: zone.minY, width: zone.width, height: fit.height)
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSBezierPath(rect: area).addClip()
    let opacity = max(0, min(100, style["opacity"] as? Int ?? 100))
    bg.withAlphaComponent(CGFloat(opacity) / 100).setFill()
    area.fill()
    // A paragraph starts where the original does. A single row stays centred on it.
    let top = rows > 1 ? area.minY : area.midY - needed / 2
    content.draw(
      with: CGRect(x: area.minX + 2, y: top, width: width, height: max(needed, area.height)),
      options: options)
  }
}

@MainActor final class PageOverlay {
  private let panel = NSPanel(
    contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
    backing: .buffered, defer: false)
  private let canvas = TranslationCanvas()
  init() {
    panel.level = .floating
    panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
    panel.ignoresMouseEvents = true
    panel.isOpaque = false
    panel.backgroundColor = .clear
    panel.hasShadow = false
    panel.sharingType = .none
    panel.contentView = canvas
  }
  var visible: Bool { panel.isVisible }
  func hide() {
    panel.orderOut(nil)
    canvas.blocks = []
  }
  func show(_ blocks: [Message], on frame: CGRect) {
    guard !blocks.isEmpty else {
      hide()
      return
    }
    panel.setFrame(frame.cocoaFrame, display: false)
    canvas.blocks = blocks
    panel.orderFrontRegardless()
  }
}
