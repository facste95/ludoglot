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
  /// One background for each column, under the blocks that have its number.
  var panels: [Message] = [] {
    didSet {
      if !NSArray(array: oldValue).isEqual(to: panels) { needsDisplay = true }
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
    let zones = blocks.map { rect($0) }
    var gathered: Set<Int> = []
    for (number, panel) in panels.enumerated() {
      let members = blocks.indices.filter {
        blocks[$0]["panel"] as? Int == number && !zones[$0].isEmpty
          && (blocks[$0]["text"] as? String)?.isEmpty == false
      }
      // Until every paragraph is ready, a whole panel would hide the original of the missing ones.
      guard members.count > 1, members.count == panel["count"] as? Int else { continue }
      drawPanel(panel, members.sorted { zones[$0].minY < zones[$1].minY })
      gathered.formUnion(members)
    }
    for (i, (block, zone)) in zip(blocks, zones).enumerated()
    where !zone.isEmpty && !gathered.contains(i) {
      guard let text = block["text"] as? String, !text.isEmpty else { continue }
      var style = block["style"] as? Message ?? [:]
      if style["align"] == nil {
        style["align"] = Self.columnAlignment(zone, in: zones)
      }
      let rows = block["rows"] as? Int ?? 1
      let line = (block["line"] as? Double).map { $0 * bounds.height }
      let height = line ?? zone.height / CGFloat(rows)
      var place = zone
      if rows == 1, let sides = block["sides"] as? [Double], sides.count == 2 {
        let needed = (text as NSString).size(withAttributes: [
          .font: Self.font(style, size(style, line: height))
        ]).width * Self.slightlySmaller + 6
        place = Self.widened(
          zone, to: needed, from: sides[0] * bounds.width, until: sides[1] * bounds.width,
          align: style["align"] as? String ?? "center")
      }
      drawLabel(
        text, style: style, in: place, line: height, rows: rows, room: room(block, zone))
    }
  }

  /// A label looks better a little smaller than far outside its place.
  private static let slightlySmaller: CGFloat = 0.85

  /// A longer word takes the free space beside its label before it gets much smaller.
  static func widened(
    _ zone: CGRect, to needed: CGFloat, from left: CGFloat, until right: CGFloat, align: String
  ) -> CGRect {
    let missing = needed - zone.width
    guard missing > 0 else { return zone }
    let before = max(0, zone.minX - left)
    let after = max(0, right - zone.maxX)
    var shift = align == "left" ? 0 : align == "right" ? min(missing, before) : min(missing / 2, before)
    let extra = min(missing - shift, after)
    if align == "center" { shift = min(missing - extra, before) }
    return CGRect(
      x: zone.minX - shift, y: zone.minY, width: zone.width + shift + (align == "right" ? 0 : extra),
      height: zone.height)
  }

  private func rect(_ block: Message) -> CGRect {
    guard let b = block["box"] as? [Double], b.count == 4 else { return .zero }
    return CGRect(x: b[0], y: b[1], width: b[2], height: b[3]).scaled(to: bounds.size)
      .intersection(bounds)
  }

  /// The height a text can take without covering anything else.
  private func room(_ block: Message, _ zone: CGRect) -> CGFloat {
    let room = (block["room"] as? Double ?? 0) * bounds.height
    return min(max(zone.height, room), bounds.maxY - zone.minY)
  }

  // MARK: Panels

  struct Stack {
    /// How much smaller than in the game the text is, for all the paragraphs together.
    var scale: CGFloat
    var tops: [CGFloat]
    /// The paragraphs to show in turn. More than one group only without any room left.
    var pages: [Range<Int>]
  }

  /// Places the paragraphs of a panel one after the other. Each one stays where its original is,
  /// unless a longer translation above pushes it down or the end of the panel pushes it up.
  static func stack(
    _ wanted: [CGRect], top: CGFloat, limit: CGFloat, smallest: CGFloat,
    height: (Int, CGFloat) -> CGFloat
  ) -> Stack {
    func gap(_ i: Int) -> CGFloat {
      min(max(2, wanted[i].minY - wanted[i - 1].maxY), max(4, wanted[i].height * 0.6))
    }
    var scale: CGFloat = 1
    while true {
      let heights = wanted.indices.map { height($0, scale) }
      var tops: [CGFloat] = []
      for i in wanted.indices {
        let free = i == 0 ? top : tops[i - 1] + heights[i - 1] + gap(i)
        tops.append(max(wanted[i].minY, free))
      }
      var end = limit
      for i in wanted.indices.reversed() {
        tops[i] = min(tops[i], end - heights[i])
        end = tops[i] - (i == 0 ? 0 : gap(i))
      }
      if tops[0] >= top - 0.5 { return Stack(scale: scale, tops: tops, pages: [wanted.indices]) }
      if scale <= smallest {
        var pages: [Range<Int>] = []
        var start = 0
        var y = top
        for i in wanted.indices {
          if i > start && y + heights[i] > limit {
            pages.append(start..<i)
            start = i
            y = top
          }
          tops[i] = y
          y += heights[i] + (i + 1 < wanted.count ? gap(i + 1) : 0)
        }
        pages.append(start..<wanted.count)
        return Stack(scale: scale, tops: tops, pages: pages)
      }
      scale = max(smallest, scale * 0.95)
    }
  }

  private func drawPanel(_ panel: Message, _ members: [Int]) {
    let base = panel["style"] as? Message ?? [:]
    let area = rect(panel).insetBy(dx: -6, dy: -4).intersection(bounds)
    let bottom = min(bounds.maxY, max(area.maxY, rect(panel).minY + room(panel, rect(panel)) - 2))
    let background = color(base["background"], fallback)
    let left = area.minX + 6
    let right = area.maxX - 4
    var zones: [CGRect] = []
    var sizes: [CGFloat] = []
    var styles: [Message] = []
    for i in members {
      let zone = rect(blocks[i])
      let style = blocks[i]["style"] as? Message ?? [:]
      let rows = blocks[i]["rows"] as? Int ?? 1
      let line = (blocks[i]["line"] as? Double).map { $0 * bounds.height }
      sizes.append(size(style, line: line ?? zone.height / CGFloat(rows)))
      styles.append(style)
      // Translations are often longer, so each paragraph can use the whole width of the column.
      switch style["align"] as? String ?? "left" {
      case "center":
        zones.append(CGRect(x: left, y: zone.minY, width: right - left, height: zone.height))
      case "right":
        zones.append(CGRect(x: left, y: zone.minY, width: zone.maxX - left, height: zone.height))
      default:
        zones.append(CGRect(x: zone.minX, y: zone.minY, width: right - zone.minX, height: zone.height))
      }
    }
    func content(_ i: Int, _ scale: CGFloat) -> NSAttributedString {
      attributed(
        blocks[members[i]]["text"] as? String ?? "", style: styles[i], on: background,
        size: max(Self.minimumSize, sizes[i] * scale), align: styles[i]["align"] as? String ?? "left")
    }
    let smallest = min(1, Self.minimumSize / (sizes.max() ?? Self.minimumSize))
    let stack = Self.stack(zones, top: area.minY + 2, limit: bottom, smallest: smallest) { i, scale in
      Self.height(content(i, scale), width: zones[i].width)
    }
    if stack.pages.count > 1 { hasPages = true }
    let page = stack.pages[lastPage % stack.pages.count]
    let end = page.map { stack.tops[$0] + Self.height(content($0, stack.scale), width: zones[$0].width) }
      .max() ?? area.maxY
    let filled = CGRect(
      x: area.minX, y: area.minY, width: area.width,
      height: min(bottom + 2, max(area.maxY, end + 4)) - area.minY)
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    let shape = NSBezierPath(roundedRect: filled, xRadius: 4, yRadius: 4)
    shape.addClip()
    background.withAlphaComponent(opacity(base)).setFill()
    shape.fill()
    for i in page {
      content(i, stack.scale).draw(
        with: CGRect(
          x: zones[i].minX, y: stack.tops[i], width: zones[i].width,
          height: .greatestFiniteMagnitude), options: Self.drawing)
    }
  }

  private static let drawing: NSString.DrawingOptions = [.usesLineFragmentOrigin, .usesFontLeading]
  private static func height(_ content: NSAttributedString, width: CGFloat) -> CGFloat {
    ceil(
      content.boundingRect(
        with: CGSize(width: max(1, width), height: .greatestFiniteMagnitude), options: drawing
      ).height)
  }

  // MARK: Look

  private func opacity(_ style: Message) -> CGFloat {
    CGFloat(max(0, min(100, style["opacity"] as? Int ?? 100))) / 100
  }

  private func size(_ style: Message, line: CGFloat) -> CGFloat {
    // A chosen size refers to a surface 800 points high.
    let chosen = (style["size"] as? NSNumber).map { CGFloat($0.doubleValue) * bounds.height / 800 }
    return max(Self.minimumSize, chosen ?? min(60, line * 0.82))
  }

  private static func font(_ style: Message, _ size: CGFloat) -> NSFont {
    let design: NSFontDescriptor.SystemDesign =
      style["font"] as? String == "serif"
      ? .serif : style["font"] as? String == "mono" ? .monospaced : .default
    let font = NSFont.systemFont(ofSize: size, weight: .medium)
    return NSFont(
      descriptor: font.fontDescriptor.withDesign(design) ?? font.fontDescriptor, size: size) ?? font
  }

  /// The contrast between two colours, from 1 to 21, as in the accessibility rules of the web.
  static func contrast(_ a: NSColor, _ b: NSColor) -> CGFloat {
    func light(_ color: NSColor) -> CGFloat {
      func linear(_ v: CGFloat) -> CGFloat { v <= 0.04045 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4) }
      return 0.2126 * linear(color.redComponent) + 0.7152 * linear(color.greenComponent)
        + 0.0722 * linear(color.blueComponent)
    }
    let (x, y) = (light(a), light(b))
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)
  }

  /// The engine already chooses readable colours. This only covers a background it did not know.
  private func ink(_ style: Message, on background: NSColor) -> NSColor {
    let white = NSColor(srgbRed: 1, green: 1, blue: 1, alpha: 1)
    let black = NSColor(srgbRed: 0, green: 0, blue: 0, alpha: 1)
    let wanted = color(style["color"], white)
    if style["customInk"] as? Bool == true || Self.contrast(wanted, background) >= 2.9 { return wanted }
    return Self.contrast(white, background) >= Self.contrast(black, background) ? white : black
  }

  private func attributed(
    _ text: String, style: Message, on background: NSColor, size: CGFloat, align: String
  ) -> NSAttributedString {
    let paragraph = NSMutableParagraphStyle()
    paragraph.alignment = align == "right" ? .right : align == "center" ? .center : .left
    return NSAttributedString(
      string: text,
      attributes: [
        .font: Self.font(style, size), .foregroundColor: ink(style, on: background),
        .paragraphStyle: paragraph,
      ])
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
          return Fit(size: size, height: max(height, min(room, needed)), pages: [whole])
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
    let wanted = size(style, line: line)
    let width = max(1, zone.width - 4)
    let fit = Self.fit(
      text, wanted: wanted, width: width, height: zone.height, room: room, rows: rows,
      font: { Self.font(style, $0) })
    if fit.pages.count > 1 { hasPages = true }
    let page = (text as NSString).substring(with: fit.pages[lastPage % fit.pages.count])

    let content = attributed(
      page, style: style, on: bg, size: fit.size,
      align: style["align"] as? String ?? (rows == 1 ? "center" : "left"))
    let needed = Self.height(content, width: width)
    let area = CGRect(x: zone.minX, y: zone.minY, width: zone.width, height: fit.height)
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSBezierPath(rect: area).addClip()
    bg.withAlphaComponent(opacity(style)).setFill()
    area.fill()
    // A paragraph starts where the original does. A single row stays centred on it.
    let top = rows > 1 ? area.minY : area.midY - needed / 2
    content.draw(
      with: CGRect(x: area.minX + 2, y: top, width: width, height: max(needed, area.height)),
      options: Self.drawing)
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
    canvas.panels = []
  }
  func show(_ blocks: [Message], panels: [Message] = [], on frame: CGRect) {
    guard !blocks.isEmpty else {
      hide()
      return
    }
    panel.setFrame(frame.cocoaFrame, display: false)
    canvas.panels = panels
    canvas.blocks = blocks
    panel.orderFrontRegardless()
  }
}
