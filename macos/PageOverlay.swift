import AppKit

@MainActor final class TranslationCanvas: NSView {
  override var isFlipped: Bool { true }
  var blocks: [Message] = [] { didSet { needsDisplay = true } }
  private let fallback = NSColor(srgbRed: 0.05, green: 0.07, blue: 0.1, alpha: 1)

  private func color(_ value: Any?, _ defaultColor: NSColor) -> NSColor {
    guard let hex = value as? String, hex.count == 7, let n = UInt32(hex.dropFirst(), radix: 16)
    else {
      return defaultColor
    }
    return NSColor(
      srgbRed: CGFloat(n >> 16) / 255, green: CGFloat((n >> 8) & 255) / 255,
      blue: CGFloat(n & 255) / 255, alpha: 1)
  }

  static func expanded(_ index: Int, in zones: [CGRect], bounds: CGRect, fits: (CGRect) -> Bool)
    -> CGRect
  {
    let source = zones[index]
    var card = source
    for amount in [2.0, 6, 14, 28, 54, 96, 160] {
      let next = source.insetBy(dx: -amount, dy: 0).intersection(bounds)
      if zones.enumerated().contains(where: { $0.offset != index && $0.element.intersects(next) }) {
        break
      }
      card = next
      if fits(card) { break }
    }
    return card
  }

  override func draw(_ dirtyRect: NSRect) {
    NSColor.clear.setFill()
    dirtyRect.fill(using: .copy)
    let zones: [CGRect] = blocks.map { block in
      guard let b = block["box"] as? [Double], b.count == 4 else { return .zero }
      return CGRect(x: b[0], y: b[1], width: b[2], height: b[3]).scaled(to: bounds.size)
        .intersection(bounds)
    }
    var occupied = zones
    for (i, block) in blocks.enumerated() {
      guard let text = block["text"] as? String, !text.isEmpty, !zones[i].isEmpty else { continue }
      drawLabel(text, style: block["style"] as? Message ?? [:], at: i, occupied: &occupied)
    }
  }

  private func drawLabel(_ text: String, style: Message, at i: Int, occupied: inout [CGRect]) {
    let paragraph = NSMutableParagraphStyle()
    paragraph.alignment =
      style["align"] as? String == "right"
      ? .right
      : (style["align"] as? String == "center" || (style["align"] == nil && occupied[i].height < 48)
        ? .center : .left)
    let bg = color(style["background"], fallback)
    let fg = color(style["color"], NSColor(srgbRed: 1, green: 1, blue: 1, alpha: 1))
    let ink =
      abs(fg.brightnessComponent - bg.brightnessComponent) > 0.42
      ? fg : (bg.brightnessComponent > 0.52 ? NSColor.black : NSColor.white)
    let design: NSFontDescriptor.SystemDesign =
      style["font"] as? String == "serif"
      ? .serif : style["font"] as? String == "mono" ? .monospaced : .default
    let zone = occupied[i]
    let preferred =
      (style["size"] as? Double).map { $0 * bounds.height / 800 } ?? zone.height * 0.92
    var size = min(38, max(11, floor(min(preferred, zone.height * 0.79))))
    var card = zone
    var content = NSAttributedString()
    var measured = CGRect.zero
    let options: NSString.DrawingOptions = [.usesLineFragmentOrigin, .usesFontLeading]
    func fits(_ rect: CGRect) -> Bool {
      let font = NSFont.systemFont(ofSize: size, weight: .medium)
      let face =
        NSFont(
          descriptor: font.fontDescriptor.withDesign(design) ?? font.fontDescriptor, size: size)
        ?? font
      content = NSAttributedString(
        string: text,
        attributes: [.font: face, .paragraphStyle: paragraph, .foregroundColor: ink])
      measured = content.boundingRect(
        with: CGSize(width: max(1, rect.width - 4), height: 10000), options: options)
      return ceil(measured.height) <= rect.height && measured.width <= rect.width
    }
    func free(_ rect: CGRect) -> Bool {
      !occupied.enumerated().contains { $0.offset != i && $0.element.intersects(rect) }
    }
    card = Self.expanded(i, in: occupied, bounds: bounds, fits: fits)
    let padded = card.insetBy(dx: 0, dy: -2).intersection(bounds)
    if free(padded) { card = padded }
    while !fits(card) && size > 10 { size -= 1 }
    if !fits(card) {
      let larger = card.insetBy(dx: 0, dy: -ceil(measured.height - card.height) / 2 - 1)
        .intersection(bounds)
      if free(larger) { card = larger }
    }
    occupied[i] = card
    bg.setFill()
    NSBezierPath(roundedRect: card, xRadius: 2, yRadius: 2).fill()
    NSGraphicsContext.saveGraphicsState()
    NSBezierPath(rect: card).addClip()
    let overflow = max(0, ceil(measured.height) - card.height)
    let step = max(size * 1.15, card.height - size * 1.25)
    let page = floor(ProcessInfo.processInfo.systemUptime / 3.5).truncatingRemainder(
      dividingBy: 1 + ceil(overflow / step))
    content.draw(
      with: CGRect(
        x: card.minX + 2,
        y: card.minY + max(0, (card.height - measured.height) / 2) - min(overflow, step * page),
        width: max(1, card.width - 4), height: ceil(measured.height) + 2), options: options)
    NSGraphicsContext.restoreGraphicsState()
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
