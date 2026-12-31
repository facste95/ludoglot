import AppKit

extension Check {
  /// Exercise Vision and colour measurement on one image, without capturing a window.
  static func checkMeasuredShades() {
    let frame = CGContext(
      data: nil, width: 800, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    for x in 0..<800 {
      frame.setFillColor(red: CGFloat(x) / 1600, green: 0.15, blue: 0.25, alpha: 1)
      frame.fill(CGRect(x: x, y: 0, width: 1, height: 200))
    }
    frame.textPosition = CGPoint(x: 80, y: 80)
    CTLineDraw(
      CTLineCreateWithAttributedString(NSAttributedString(
        string: "Return to the village", attributes: [
          .font: NSFont(name: "Helvetica", size: 64)!, .foregroundColor: NSColor.white,
        ])), frame)
    let result = WindowOCR.read(frame.makeImage()!, timeout: 90, accurate: false)
    precondition(result?.timedOut == false, "Vision did not finish")
    guard let line = result?.lines.first, let box = line["box"] as? [Double], box[2] > 0.5
    else { preconditionFailure("Missing OCR row: \(String(describing: result?.lines))") }
    guard let shades = line["shades"] as? [String], shades.count == 12
    else { preconditionFailure("Expected 12 shades on a gradient: \(line)") }
    for (i, shade) in shades.enumerated() {
      let x = box[0] + box[2] * (Double(i % 6) + 0.5) / 6
      guard shade.count == 7, shade.first == "#", let rgb = Int(shade.dropFirst(), radix: 16)
      else { preconditionFailure("Invalid shade \(shade)") }
      precondition(
        abs((rgb >> 16) - Int(x * 127.5)) <= 12 && abs(((rgb >> 8) & 255) - 38) <= 12
          && abs((rgb & 255) - 64) <= 12, "Gradient cell \(i): \(shade)")
    }
  }

  /// A word drawn over a scene, as Vision reads it.
  private static func measured(
    _ word: String, _ color: NSColor, size: CGFloat = 40, _ scene: (CGContext, CGRect) -> Void
  ) -> Message {
    let frame = CGContext(
      data: nil, width: 800, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    let line = CTLineCreateWithAttributedString(NSAttributedString(
      string: word, attributes: [.font: NSFont(name: "Helvetica-Bold", size: size)!, .foregroundColor: color]))
    frame.textPosition = CGPoint(x: 300, y: 80)
    let letters = CTLineGetImageBounds(line, frame)
    scene(frame, letters.offsetBy(dx: letters.minX < 300 ? 300 : 0, dy: letters.minY < 60 ? 80 : 0))
    frame.textPosition = CGPoint(x: 300, y: 80)
    CTLineDraw(line, frame)
    let result = WindowOCR.read(frame.makeImage()!, timeout: 90, accurate: true)
    guard let found = result?.lines.first else { preconditionFailure("Missing \(word)") }
    return found
  }

  /// Upright strokes instead of letters, measured in their own box.
  private static func strokes(
    _ box: CGRect, _ width: Int, of period: Int, _ color: Int, _ scene: (CGContext) -> Void
  ) -> Message {
    let frame = CGContext(
      data: nil, width: 200, height: 60, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    scene(frame)
    for x in stride(from: Int(box.minX), to: Int(box.maxX), by: period) {
      fill(frame, color, CGRect(x: CGFloat(x), y: box.minY, width: CGFloat(width), height: box.height))
    }
    var lines: [Message] = [[
      "box": [box.minX / 200, box.minY / 60, box.width / 200, box.height / 60] as [Double]
    ]]
    WindowOCR.colors(frame.makeImage()!, lines: &lines)
    return lines[0]
  }

  private static func fill(_ frame: CGContext, _ hex: Int, _ area: CGRect) {
    let parts = [16, 8, 0].map { CGFloat(hex >> $0 & 255) / 255 }
    frame.setFillColor(CGColor(srgbRed: parts[0], green: parts[1], blue: parts[2], alpha: 1))
    frame.fill(area)
  }

  /// A button around its text is flat, an icon beside a text is a thing and a slow shade is not.
  static func checkThingsAroundText() {
    let all = CGRect(x: 0, y: 0, width: 800, height: 200)
    // The same pictures as in tests/test_shades.py, with the exact box of their letters.
    let button = strokes(CGRect(x: 40, y: 20, width: 120, height: 20), 5, of: 12, 0xffffff) { frame in
      fill(frame, 0x213141, all)
      fill(frame, 0xa23c18, CGRect(x: 0, y: 17, width: 200, height: 25))
    }
    precondition(
      button["background"] as? String == "#a23c18" && button["shades"] == nil, "Around a button: \(button)")
    for (beyond, background) in [(0, "#101420"), (3, "#e8c478")] as [(CGFloat, String)] {
      let bold = strokes(CGRect(x: 40, y: 20, width: 60, height: 20), 8, of: 10, 0xe8c478) { frame in
        fill(frame, 0x101420, all)
        let around = CGRect(x: 40, y: 20, width: 60, height: 20)
        if beyond > 0 {
          fill(frame, 0xe8c478, around.insetBy(dx: -beyond, dy: -beyond))
          for x in stride(from: 48, to: 100, by: 10) { fill(frame, 0x101420, CGRect(x: x, y: 20, width: 2, height: 20)) }
        }
      }
      precondition(
        bold["background"] as? String == background && bold["shades"] == nil, "Bold letters: \(bold)")
    }
    let icon = measured("Lantern", .white) { frame, letters in
      fill(frame, 0x213141, all)
      fill(frame, 0xffff00, CGRect(x: letters.maxX + 24, y: letters.minY, width: 30, height: letters.height))
    }
    func after(_ line: Message) -> Double? { (line["things"] as? [Any])?.last as? Double }
    precondition(after(icon).map { abs($0 - (icon["clearance"] as! [Double])[1]) < 0.001 } == true, "An icon: \(icon)")
    let slow = measured("Lantern", .white) { frame, letters in
      fill(frame, 0x213141, all)
      for step in 0..<45 {
        fill(
          frame, 0x213141 + step * 0x010101,
          CGRect(x: letters.maxX + 24 + CGFloat(step), y: 0, width: 800, height: 200))
      }
    }
    precondition(slow["things"] == nil, "A shade: \(slow)")
    let both = measured("Lantern", .white) { frame, letters in
      fill(frame, 0x213141, all)
      for step in 0..<45 {
        fill(
          frame, 0x213141 + step * 0x010101,
          CGRect(x: letters.maxX + 24 + CGFloat(step), y: 0, width: 800, height: 200))
      }
      fill(frame, 0xffff00, CGRect(x: letters.maxX + 90, y: letters.minY, width: 30, height: letters.height))
    }
    precondition(
      after(both).map { $0 > (both["clearance"] as! [Double])[1] + 0.02 } == true, "An icon over a shade: \(both)")
  }

  @MainActor static func checkDrawnShades() {
    let view = TranslationCanvas(frame: CGRect(x: 0, y: 0, width: 480, height: 160))
    let grid = Array(repeating: "#204080", count: 6) + Array(repeating: "#803020", count: 6)
    func label(_ shades: [String]) -> NSBitmapImageRep {
      view.blocks = [[
        "text": "Go", "box": [0.25, 0.25, 0.5, 0.5], "sides": [0.20, 0.80], "room": 0.6,
        "style": ["background": "#303030", "shades": shades] as Message,
      ]]
      return drawing(view)
    }
    let flat = label(Array(grid.dropLast()))
    precondition(flat.colorAt(x: 119, y: 80)!.alphaComponent == 0)
    precondition(flat.colorAt(x: 140, y: 45) == flat.colorAt(x: 140, y: 114))
    let image = label(grid)
    let top = image.colorAt(x: 140, y: 45)!
    let bottom = image.colorAt(x: 140, y: 114)!
    precondition(top.blueComponent > top.redComponent + 0.2, "Sky at the top")
    precondition(bottom.redComponent > bottom.blueComponent + 0.2, "Wall at the bottom")
    let between = image.colorAt(x: 140, y: 80)!.blueComponent
    precondition(between > bottom.blueComponent + 0.05 && between < top.blueComponent - 0.05,
      "Smooth transition")
    let edge = image.colorAt(x: 119, y: 80)!.alphaComponent
    precondition(edge > 0 && edge < 1, "Soft edge")
    precondition(image.colorAt(x: 95, y: 80)!.alphaComponent == 0, "Outside the available space")

    // Two panels that touch keep their own colour too, whichever is drawn first.
    let columns = [[0.1, "#000000"], [0.5, "#ffffff"]] as [[Any]]
    for order in [columns, columns.reversed()] {
      view.blocks = order.enumerated().flatMap { number, column in
        [0.2, 0.5].map {
          ["text": "Go", "box": [column[0], $0, 0.4, 0.3], "panel": number, "rows": 1,
            "style": ["color": column[1], "customInk": true] as Message] as Message
        }
      }
      view.panels = order.map { column in
        ["box": [column[0], 0.2, 0.4, 0.6], "count": 2, "room": 0.6,
          "style": ["background": column[1], "shades": Array(repeating: column[1], count: 12)] as Message]
      }
      let page = drawing(view)
      let dark = page.colorAt(x: 238, y: 80)!, light = page.colorAt(x: 242, y: 80)!
      precondition(dark.redComponent < 0.02 && dark.alphaComponent > 0.98, "Light over the dark panel: \(dark)")
      precondition(light.redComponent > 0.98, "Dark over the light panel: \(light)")
    }
    view.panels = []

    // Labels that touch it on every side keep their own colour up to the edge.
    let style: Message = ["background": "#000000", "color": "#000000", "customInk": true]
    let bright: Message = ["background": "#ffffff", "color": "#ffffff", "customInk": true,
      "shades": Array(repeating: "#eeeeee", count: 12)]
    let around: [[Double]] = [[0.25, 0, 0.5, 0.25], [0.25, 0.75, 0.5, 0.25], [0, 0.25, 0.25, 0.5], [0.75, 0.25, 0.25, 0.5]]
    let middle: Message = ["text": "Go", "box": [0.25, 0.25, 0.5, 0.5], "style": bright]
    let sides = around.map { ["text": "Go", "box": $0, "style": style] as Message }
    for blocks in [[middle] + sides, sides + [middle]] {
      view.blocks = blocks
      let page = drawing(view)
      for (x, y) in [(240, 38), (240, 121), (118, 80), (361, 80)] {
        precondition(page.colorAt(x: x, y: y)!.redComponent < 0.02, "A soft edge over its neighbour at \(x), \(y)")
      }
    }
  }
}
