import AppKit

@MainActor final class TranslationCanvas: NSView {
  override var isFlipped: Bool { true }
  private var started = ProcessInfo.processInfo.systemUptime
  private var pageDuration: TimeInterval = .infinity

  static func readingTime(_ characters: Int) -> TimeInterval {
    min(18, max(3.5, Double(characters) / 17))
  }

  private func keepVisible(_ characters: Int) {
    let duration = Self.readingTime(characters)
    pageDuration = pageDuration.isFinite ? max(pageDuration, duration) : duration
  }
  private var lastPage = 0
  var blocks: [Message] = [] {
    didSet {
      if NSArray(array: oldValue).isEqual(to: blocks) {
        if ProcessInfo.processInfo.systemUptime - started >= pageDuration { needsDisplay = true }
        return
      }
      // Polling the same reading must not restart the first page of a long label.
      if oldValue.compactMap({ $0["text"] as? String }) != blocks.compactMap({ $0["text"] as? String }) {
        started = ProcessInfo.processInfo.systemUptime
        pageDuration = .infinity
        lastPage = 0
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
    let now = ProcessInfo.processInfo.systemUptime
    if now - started >= pageDuration {
      started = now
      lastPage += 1
    }
    pageDuration = .infinity
    NSColor.clear.setFill()
    dirtyRect.fill(using: .copy)
    let zones = blocks.map { rect($0) }
    let panelRooms = panels.map { envelope($0) }
    let labelRooms = blocks.filter { $0["panel"] == nil }.map { envelope($0) }
    var gathered: Set<Int> = []
    for (number, panel) in panels.enumerated() {
      let members = blocks.indices.filter {
        blocks[$0]["panel"] as? Int == number && !zones[$0].isEmpty
          && (blocks[$0]["text"] as? String)?.isEmpty == false
      }
      // Until every paragraph is ready, a whole panel would hide the original of the missing ones.
      guard members.count > 1, members.count == panel["count"] as? Int else { continue }
      let neighbours = panelRooms.indices.filter { $0 != number }.map { panelRooms[$0] }
      let frame = Self.panelFrame(panelRooms[number], beside: neighbours + labelRooms, in: bounds)
      drawPanel(panel, members.sorted { zones[$0].minY < zones[$1].minY }, frame: frame)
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
  private static let slightlySmaller: CGFloat = 0.94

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

  // Reserve the entire space a neighbour may take, including longer labels.
  private func envelope(_ block: Message) -> CGRect {
    var zone = rect(block)
    zone.size.height = room(block, zone)
    if let sides = block["sides"] as? [Double], sides.count == 2 {
      zone.origin.x = sides[0] * bounds.width
      zone.size.width = (sides[1] - sides[0]) * bounds.width
    }
    return zone
  }

  // Share even a very narrow gap. Rounding independent OCR coordinates can
  // put nominally touching edges a fraction of a point on top of each other.
  static func panelFrame(_ core: CGRect, beside others: [CGRect], in bounds: CGRect) -> CGRect {
    let padded = core.insetBy(dx: -6, dy: -4).intersection(bounds)
    var left = padded.minX, right = padded.maxX, top = padded.minY
    for near in others where !near.isEmpty && near.insetBy(dx: -6, dy: -4).intersects(padded) {
      if near.maxX <= core.minX + 0.001 {
        left = max(left, (near.maxX + core.minX) / 2)
      } else if near.minX >= core.maxX - 0.001 {
        right = min(right, (near.minX + core.maxX) / 2)
      } else if near.maxY <= core.minY + 0.001 {
        top = max(top, (near.maxY + core.minY) / 2)
      }
    }
    // The lower edge already includes every available point below this panel.
    return CGRect(x: left, y: top, width: max(1, right - left), height: max(1, core.maxY - top))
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
      // Keep the text at its intended size by using spare paragraph spacing first.
      let gaps = wanted.indices.dropFirst().map(gap)
      let spare = limit - top - heights.reduce(0, +) - CGFloat(gaps.count) * 2
      let extra = gaps.reduce(0) { $0 + $1 - 2 }
      let fraction = extra > 0 ? min(1, max(0, spare / extra)) : 1
      func spacing(_ i: Int) -> CGFloat { 2 + (gaps[i - 1] - 2) * fraction }
      var tops: [CGFloat] = []
      for i in wanted.indices {
        let free = i == 0 ? top : tops[i - 1] + heights[i - 1] + spacing(i)
        tops.append(max(wanted[i].minY, free))
      }
      var end = limit
      for i in wanted.indices.reversed() {
        tops[i] = min(tops[i], end - heights[i])
        end = tops[i] - (i == 0 ? 0 : spacing(i))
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
          y += heights[i] + (i + 1 < wanted.count ? spacing(i + 1) : 0)
        }
        pages.append(start..<wanted.count)
        return Stack(scale: scale, tops: tops, pages: pages)
      }
      scale = max(smallest, scale * 0.95)
    }
  }

  private func drawPanel(_ panel: Message, _ members: [Int], frame: CGRect) {
    let base = panel["style"] as? Message ?? [:]
    let area = rect(panel).insetBy(dx: -6, dy: -4).intersection(frame)
    let bottom = max(area.maxY, frame.maxY - 2)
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
        zones.append(CGRect(x: left, y: zone.minY, width: max(1, right - left), height: zone.height))
      case "right":
        zones.append(CGRect(x: left, y: zone.minY, width: max(1, zone.maxX - left), height: zone.height))
      default:
        zones.append(CGRect(x: zone.minX, y: zone.minY, width: max(1, right - zone.minX), height: zone.height))
      }
    }
    // A dense paragraph is easier to read on two pages than in a tiny font.
    // Respect small originals and an explicit choice of type size.
    let floorSize = max(Self.minimumSize, min(14, bounds.height * 0.016))
    func content(_ i: Int, _ scale: CGFloat) -> NSAttributedString {
      attributed(
        blocks[members[i]]["text"] as? String ?? "", style: styles[i], on: background,
        size: min(sizes[i], max(floorSize, sizes[i] * scale)), align: styles[i]["align"] as? String ?? "left")
    }
    let smallest = min(1, floorSize / (sizes.max() ?? floorSize))
    let stack = Self.stack(zones, top: area.minY + 2, limit: bottom, smallest: smallest) { i, scale in
      Self.height(content(i, scale), width: zones[i].width)
    }
    // A single paragraph may already exceed the entire panel at minimum size.
    // Show its continuation before advancing to the next group of paragraphs.
    var pages: [(Range<Int>, NSRange?)] = []
    for group in stack.pages {
      let i = group.lowerBound
      let available = max(1, bottom - stack.tops[i])
      if group.count == 1, Self.height(content(i, stack.scale), width: zones[i].width) > available {
        for range in Self.split(content(i, stack.scale), width: zones[i].width, height: available) {
          pages.append((group, range))
        }
      } else {
        pages.append((group, nil))
      }
    }
    let (page, part) = pages[lastPage % pages.count]
    let end = page.map { stack.tops[$0] + Self.height(content($0, stack.scale), width: zones[$0].width) }
      .max() ?? area.maxY
    let filled = CGRect(
      x: area.minX, y: area.minY, width: area.width,
      height: min(frame.maxY, max(area.maxY, end + 4)) - area.minY)
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    let shape = NSBezierPath(roundedRect: filled, xRadius: 4, yRadius: 4)
    shape.addClip()
    background.withAlphaComponent(opacity(base)).setFill()
    shape.fill()
    var characters = 0
    for i in page {
      let full = content(i, stack.scale)
      let visible = part.map { full.attributedSubstring(from: $0) } ?? full
      characters += visible.string.count
      visible.draw(
        with: CGRect(
          x: zones[i].minX, y: stack.tops[i], width: zones[i].width,
          height: .greatestFiniteMagnitude), options: Self.drawing)
    }
    if pages.count > 1 { keepVisible(characters) }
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
    let floorSize = rows > 1 && room >= 18 ? min(wanted, 13) : minimumSize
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
        if needed <= room && needed <= height * (rows > 1 ? 1.02 : 1.3) {
          return Fit(size: size, height: max(height, min(room, needed)), pages: [whole])
        }
        if size <= growing && needed <= room {
          return Fit(size: size, height: needed, pages: [whole])
        }
      }
      guard size > floorSize else {
        let pages = needed <= room ? [whole] : split(NSAttributedString(string: text, attributes: face), width: width, height: room)
        return Fit(size: size, height: min(room, max(height, needed)), pages: pages)
      }
      size = max(floorSize, size * 0.94)
    }
  }

  static func split(
    _ content: NSAttributedString, width: CGFloat, height: CGFloat
  ) -> [NSRange] {
    let text = content.string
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
    let page = (text as NSString).substring(with: fit.pages[lastPage % fit.pages.count])

    if fit.pages.count > 1 { keepVisible(page.count) }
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
