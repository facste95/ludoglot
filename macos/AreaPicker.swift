import AppKit

enum Selection {
  static let unit = CGRect(x: 0, y: 0, width: 1, height: 1)

  static func panel(for frame: CGRect, in available: CGRect, controls: CGSize) -> CGRect {
    let scale = min(
      1, available.width / frame.width,
      (available.height - controls.height) / frame.height)
    let width = max(controls.width, frame.width * scale)
    let height = frame.height * scale
    let x = min(max(frame.midX - width / 2, available.minX), available.maxX - width)
    let y = min(
      max(frame.midY - height / 2 - controls.height, available.minY),
      available.maxY - height - controls.height)
    return CGRect(x: x, y: y, width: width, height: height + controls.height)
  }

  static func rect(from start: CGPoint, to end: CGPoint, in size: CGSize) -> CGRect? {
    let drag = CGRect(
      x: min(start.x, end.x), y: min(start.y, end.y),
      width: abs(end.x - start.x), height: abs(end.y - start.y)
    )
    .intersection(CGRect(origin: .zero, size: size))
    guard drag.width >= 8, drag.height >= 8 else { return nil }
    return CGRect(
      x: drag.minX / size.width, y: drag.minY / size.height,
      width: drag.width / size.width, height: drag.height / size.height)
  }
}

extension CGRect {
  var fractions: [Double] { [minX, minY, width, height] }
  func scaled(to size: CGSize) -> CGRect {
    CGRect(
      x: minX * size.width, y: minY * size.height,
      width: width * size.width, height: height * size.height)
  }
  var cocoaFrame: CGRect {
    CGRect(
      x: minX, y: (NSScreen.screens.first?.frame.maxY ?? 0) - maxY, width: width, height: height)
  }
}

@MainActor final class AreaPicker: NSView {
  private final class PickerPanel: NSPanel {
    override var canBecomeKey: Bool { true }
  }
  var preview: NSImage?
  private var begin: CGPoint?
  private var inlineHint = false
  private lazy var confirm = NSButton(title: "Confirm", target: self, action: #selector(accept))
  private var region: CGRect? {
    didSet {
      confirm.isEnabled = region != nil
      needsDisplay = true
    }
  }
  private let finish: (CGRect?) -> Void
  private let target: GameWindow
  override var isFlipped: Bool { true }
  override var acceptsFirstResponder: Bool { true }

  init(target: GameWindow, finish: @escaping (CGRect?) -> Void) {
    self.target = target
    self.finish = finish
    super.init(frame: CGRect(origin: .zero, size: target.frame.size))
  }
  required init?(coder: NSCoder) { nil }

  func present(previous: CGRect? = nil) {
    // Keep the entire surface accessible, including windows partly outside the desktop.
    let targetFrame = target.frame.cocoaFrame
    let screen =
      NSScreen.screens.first {
        $0.frame.contains(
          NSPoint(x: targetFrame.midX, y: targetFrame.midY))
      } ?? NSScreen.main
    guard let screen else { return }
    let available = screen.visibleFrame.insetBy(dx: 8, dy: 8)
    let cancel = NSButton(title: "Cancel", target: self, action: #selector(cancelOperation(_:)))
    cancel.keyEquivalent = "\u{1b}"
    confirm.keyEquivalent = "\r"
    let buttons = NSStackView(views: [cancel, confirm])
    let size = buttons.fittingSize
    let padding: CGFloat = 12
    let bar = size.height + 2 * padding
    let rect = Selection.panel(
      for: targetFrame, in: available,
      controls: CGSize(width: size.width + 2 * padding, height: bar))
    let height = rect.height - bar
    let width = height * targetFrame.width / targetFrame.height
    let picker = PickerPanel(
      contentRect: rect, styleMask: [.borderless], backing: .buffered, defer: false)
    picker.level = .floating
    picker.hasShadow = true
    picker.collectionBehavior = [.fullScreenAuxiliary]
    picker.isReleasedWhenClosed = false
    frame = NSRect(x: (rect.width - width) / 2, y: bar, width: width, height: height)
    region = previous
    buttons.frame = NSRect(
      x: rect.width - size.width - padding, y: padding, width: size.width, height: size.height)
    let container = NSView(frame: NSRect(origin: .zero, size: rect.size))
    container.addSubview(self)
    container.addSubview(buttons)
    let tip = NSTextField(labelWithString: "Drag to select the area to read")
    tip.frame.origin = CGPoint(x: padding, y: (bar - tip.frame.height) / 2)
    inlineHint = buttons.frame.minX < tip.frame.maxX + padding
    if !inlineHint { container.addSubview(tip) }
    picker.contentView = container
    picker.makeKeyAndOrderFront(nil)
    picker.makeFirstResponder(self)
    let response = NSApp.runModal(for: picker)
    picker.orderOut(nil)
    removeFromSuperview()
    picker.contentView = nil
    finish(response == .OK ? region : nil)
  }
  @objc private func accept() {
    if region != nil { NSApp.stopModal(withCode: .OK) }
  }
  override func resetCursorRects() { addCursorRect(bounds, cursor: .crosshair) }
  override func keyDown(with event: NSEvent) {
    switch event.keyCode {
    case 53: cancelOperation(nil)
    case 36, 76: accept()
    default: super.keyDown(with: event)
    }
  }
  override func cancelOperation(_ sender: Any?) {
    region = nil
    NSApp.stopModal()
  }
  override func mouseDown(with event: NSEvent) {
    begin = convert(event.locationInWindow, from: nil)
    region = nil
  }
  override func mouseDragged(with event: NSEvent) {
    guard let begin else { return }
    region = Selection.rect(
      from: begin, to: convert(event.locationInWindow, from: nil), in: bounds.size)
  }
  override func mouseUp(with event: NSEvent) {
    mouseDragged(with: event)
    begin = nil
  }
  override func draw(_ dirtyRect: NSRect) {
    preview?.draw(
      in: bounds, from: .zero, operation: .copy, fraction: 1, respectFlipped: true, hints: nil)
    NSColor.black.withAlphaComponent(0.42).setFill()
    let shade = NSBezierPath(rect: bounds)
    if let region {
      let crop = region.scaled(to: bounds.size)
      shade.append(NSBezierPath(rect: crop))
      shade.windingRule = .evenOdd
      shade.fill()
      NSColor.systemYellow.setStroke()
      NSBezierPath(rect: crop).stroke()
    } else if inlineHint {
      let hint = " Drag to select " as NSString
      hint.draw(
        at: CGPoint(x: 8, y: 8),
        withAttributes: [
          .backgroundColor: NSColor.black,
          .foregroundColor: NSColor.white, .font: NSFont.systemFont(ofSize: 13, weight: .medium),
        ])
    }
  }
}
