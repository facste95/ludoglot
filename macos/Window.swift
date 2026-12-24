import AppKit
import CryptoKit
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
    if bundle == "local.giocorapido.writ-of-flight" { return "game:Writ of Flight" }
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
}

extension GameWindow {
  /// A row of the window list, if it is a window that can be read.
  private init?(_ row: [String: Any]) {
    guard row["kCGWindowLayer"] as? Int == 0,
      let id = row["kCGWindowNumber"] as? UInt32,
      let pid = row["kCGWindowOwnerPID"] as? pid_t, pid != getpid(),
      let owner = row["kCGWindowOwnerName"] as? String,
      let bounds = row["kCGWindowBounds"] as? [String: CGFloat],
      let x = bounds["X"], let y = bounds["Y"],
      let w = bounds["Width"], let h = bounds["Height"], w > 220, h > 110,
      let app = NSRunningApplication(processIdentifier: pid)
    else { return nil }
    let visible = row["kCGWindowIsOnscreen"] as? Bool == true
    let title = row["kCGWindowName"] as? String ?? ""
    if !visible && (app.activationPolicy != .regular || title.isEmpty) { return nil }
    self.init(
      id: id, pid: pid, owner: owner, title: title,
      frame: CGRect(x: x, y: y, width: w, height: h), bundle: app.bundleIdentifier ?? "",
      onScreen: visible)
    if blocked { return nil }
  }
  static func visible() -> [GameWindow] {
    let rows =
      CGWindowListCopyWindowInfo([.optionAll, .excludeDesktopElements], 0)
      as? [[String: Any]] ?? []
    return rows.compactMap(GameWindow.init)
  }
  /// The same window now. A session asks ten times a second, so the other windows are left out.
  static func current(_ window: GameWindow) -> GameWindow? {
    let rows = CGWindowListCopyWindowInfo(.optionIncludingWindow, window.id) as? [[String: Any]]
    return rows?.first.flatMap(GameWindow.init).flatMap {
      $0.id == window.id && $0.pid == window.pid && $0.bundle == window.bundle ? $0 : nil
    }
  }
}

enum WindowOCR {
  struct Result {
    var text = ""
    var box: [Double] = []
    var lines: [Message] = []
    var timedOut = false
    /// The rows whose end was not read well: the part that is right, and their place.
    var doubts: [(start: String, sure: Bool, box: CGRect)] = []
  }
  typealias Candidate = (text: String, confidence: Float, box: CGRect)

  static func recognize(
    timeout: Int, accurate: Bool = false, vocabulary: [String] = [],
    perform: (VNRecognizeTextRequest) throws -> [Candidate]
  ) -> Result? {
    // Starting the accurate recognizer can also block fast requests in the same process.
    // Use only one recognizer per frame. Fast assigns 0.5 even to clear game controls.
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = accurate ? .accurate : .fast
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = true
    request.customWords = vocabulary
    let end = ProcessInfo.processInfo.systemUptime + Double(timeout)
    let timer = DispatchWorkItem { request.cancel() }
    DispatchQueue.global().asyncAfter(deadline: .now() + Double(timeout), execute: timer)
    defer { timer.cancel() }
    do {
      let hits = try perform(request)
      guard ProcessInfo.processInfo.systemUptime <= end else { return Result(timedOut: true) }
      return result(hits, accurate: accurate)
    } catch {
      return ProcessInfo.processInfo.systemUptime >= end - 0.02 ? Result(timedOut: true) : nil
    }
  }

  /// The accurate recognizer sometimes reads a quotation mark as Vietnamese letters: "caseạii" for
  /// `case?"`, or "1. -¿ẠI was" for `1. - "I was`. Returns the text without them, or nothing for a
  /// good row.
  static func withoutGarble(_ text: String) -> String? {
    let wrong = "[\u{1EA0}-\u{1EF9}\u{0400}-\u{04FF}¿¡]"
    guard let run = text.range(of: "\(wrong)+(\(wrong)|[il])*", options: .regularExpression) else {
      return nil
    }
    var start = String(text[..<run.lowerBound])
    let end = text[run.upperBound...]
    if end.filter(\.isLetter).count < 2 {
      if start.hasSuffix("ei") { start.removeLast() }  // The first stroke of the wrong letters.
      return start
    }
    let opens = start.hasSuffix("-") || start.hasSuffix(":")
    return start + (opens ? " \"" : "\"") + end
  }

  /// Corrects the signs that the recognizer confuses in rows that are otherwise right:
  /// `mysterious.ii"` for `mysterious."` and `[Easy: Success|` for `[Easy: Success]`.
  static func tidy(_ text: String) -> String {
    text
      .replacingOccurrences(
        of: "[\"”]?([.?!])[\"”]?[il]{1,2}[\"”]?$", with: "$1\"", options: .regularExpression)
      .replacingOccurrences(
        of: "(\\[[^\\[\\]|]{2,40})\\|", with: "$1]", options: .regularExpression)
  }

  /// Reads these rows again, each one alone. A sentence would lose its last word, or gain a wrong one.
  static func again(_ image: CGImage, _ vocabulary: [String], _ result: inout Result) {
    let whole = CGRect(x: 0, y: 0, width: image.width, height: image.height)
    for (start, sure, box) in result.doubts.prefix(8) {
      let row = CGRect(x: box.minX, y: 1 - box.maxY, width: box.width, height: box.height)
      let place = row.scaled(to: whole.size)
      var text = sure ? start : ""
      // The result changes with the margins.
      for (across, down) in [(1.0, 0.3), (0.6, 0.15), (0.2, 0.1)] {
        let part = place.insetBy(dx: -place.height * across, dy: -place.height * down).integral
        guard let crop = image.cropping(to: part.intersection(whole)) else { continue }
        let found = recognize(timeout: 2, accurate: true, vocabulary: vocabulary) { request in
          try VNImageRequestHandler(cgImage: crop).perform([request])
          return (request.results ?? []).compactMap { row in
            row.topCandidates(1).first.map { ($0.string, $0.confidence, row.boundingBox) }
          }
        }
        if let better = found?.lines.compactMap({ $0["text"] as? String })
          .first(where: {
            withoutGarble($0) == nil
              && (sure ? $0.hasPrefix(start.prefix(4)) : $0.count > start.count / 2)
          })
        {
          text = better
          break
        }
      }
      guard !text.isEmpty else { continue }
      result.lines.append(["text": text, "box": [row.minX, row.minY, row.width, row.height] as [Double]])
      result.text += " " + text
    }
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

  private static func result(_ hits: [Candidate], accurate: Bool) -> Result {
    let threshold: Float = accurate ? 0.7 : 0.5
    var result = Result()
    var frame = CGRect.null
    for hit in hits {
      let b = hit.box.intersection(Selection.unit)
      guard !b.isEmpty else { continue }
      let good = accurate ? withoutGarble(hit.text) : nil
      let sure = hit.confidence >= threshold
      // A whole sentence is worth a second reading, unlike the decorations of a screen.
      let isSentence = hit.text.split(separator: " ").count > 2 && hit.text.count > 11
      if good != nil ? (good!.filter(\.isLetter).count > 1) : (accurate && !sure && isSentence) {
        // Low confidence is normal in a row with wrong letters.
        result.doubts.append((good ?? hit.text, good != nil, b))
        frame = frame.union(b)
        continue
      }
      guard sure else { continue }
      result.lines.append([
        "text": accurate ? tidy(hit.text) : hit.text, "box": [b.minX, 1 - b.maxY, b.width, b.height] as [Double],
      ])
      frame = frame.union(b)
      result.text += (result.text.isEmpty ? "" : " ") + hit.text
    }
    if !frame.isNull {
      result.box = [frame.minX, 1 - frame.maxY, frame.width, frame.height]
    }
    return result
  }

  /// The most common colour of a row and of the space around it. The borders of a button would mislead samples on its edge.
  private static func background(
    of row: CGRect, pixels: UnsafeMutablePointer<UInt8>, width: Int
  ) -> [Int]? {
    var groups: [Int: [[Int]]] = [:]
    for y in stride(from: row.minY, to: row.maxY, by: max(1, row.height / 11)) {
      for x in stride(from: row.minX, to: row.maxX, by: max(1, row.width / 60)) {
        let at = 4 * (Int(y) * width + Int(x))
        let color = (0..<3).map { Int(pixels[at + $0]) }
        groups[color.reduce(0) { $0 * 8 + $1 / 32 }, default: []].append(color)
      }
    }
    guard let common = groups.values.max(by: { $0.count < $1.count }) else { return nil }
    return (0..<3).map { channel in
      let values = common.map { $0[channel] }.sorted()
      return values[values.count / 2]
    }
  }

  /// The colour of the letters: the samples furthest in brightness from the background. An outline
  /// or a shadow can cover more pixels than the letters, but it is closer to the background.
  /// The start of a line is left out, because a name or a number often has its own colour.
  private static func ink(
    in row: CGRect, on background: [Int], pixels: UnsafeMutablePointer<UInt8>, width: Int
  ) -> [Int]? {
    func light(_ c: [Int]) -> Int { 299 * c[0] + 587 * c[1] + 114 * c[2] }
    let base = light(background)
    var samples: [(far: Int, color: [Int])] = []
    for y in stride(from: row.minY + 1, to: row.maxY - 1, by: max(1, row.height / 9)) {
      for x in stride(from: row.minX + row.width * 0.4, to: row.maxX - 1, by: max(1, row.width / 100)) {
        let at = 4 * (Int(y) * width + Int(x))
        let color = (0..<3).map { Int(pixels[at + $0]) }
        samples.append((abs(light(color) - base), color))
      }
    }
    guard samples.count >= 20 else { return nil }
    samples.sort { $0.far > $1.far }
    let best = samples.prefix(max(5, samples.count / 20))
    return (0..<3).map { channel in
      let values = best.map { $0.color[channel] }.sorted()
      return values[values.count / 2]
    }
  }

  // Measure side space on the original pixels. A vertical change can be an
  // icon, a button border or artwork even if Vision found no text there.
  private static func clearance(
    _ row: CGRect, _ base: [Int], _ pixels: UnsafePointer<UInt8>, _ width: Int, _ height: Int
  ) -> [Double] {
    let ys = (1...7).map { min(height - 1, max(0, Int(row.minY + row.height * CGFloat($0) / 8))) }
    func edge(_ start: Int, _ step: Int) -> Double {
      let reach = min(360, max(12, Int(8 * row.height)))
      for distance in 0..<reach {
        let x = start + step * distance
        if x < 0 || x >= width { break }
        var changes = 0
        for y in ys {
          let offset = 4 * (y * width + x)
          let delta = max(abs(Int(pixels[offset]) - base[0]),
                          abs(Int(pixels[offset + 1]) - base[1]),
                          abs(Int(pixels[offset + 2]) - base[2]))
          changes += delta >= 85 ? 2 : (delta >= 36 ? 1 : 0)
          if changes >= 3 {
            return Double(min(width, max(0, x - step * 2))) / Double(width)
          }
        }
      }
      return step < 0 ? 0 : 1
    }
    return [edge(Int(row.minX) - 3, -1), edge(Int(ceil(row.maxX)) + 2, 1)]
  }

  // The pixels never leave this scan.
  private static func colors(_ image: CGImage, lines: inout [Message]) {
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
      guard let background = background(
        of: row.insetBy(dx: -4, dy: -3).intersection(bounds), pixels: pixels, width: w)
      else { continue }
      func hex(_ c: [Int]) -> String { String(format: "#%02x%02x%02x", c[0], c[1], c[2]) }
      lines[i]["background"] = hex(background)
      lines[i]["clearance"] = clearance(row, background, pixels, w, h)
      if let ink = ink(in: row.intersection(bounds), on: background, pixels: pixels, width: w) {
        lines[i]["ink"] = hex(ink)
      }
    }
  }

  /// What the last reading depends on: the pixels, reduced to a fingerprint, and the options.
  private struct Seen: Equatable {
    let window: CGWindowID
    let bounds: CGRect
    let accurate: Bool
    let vocabulary: [String]
    let pixels: SHA256.Digest
  }
  private static let lock = NSLock()
  private static var last: (seen: Seen, result: Result)?

  /// The fingerprint of a part of an image. It keeps no pixels.
  static func fingerprint(_ image: CGImage, _ bounds: CGRect) -> SHA256.Digest? {
    guard image.bitsPerPixel % 8 == 0, let data = image.dataProvider?.data,
      let start = CFDataGetBytePtr(data)
    else { return nil }
    defer { withExtendedLifetime(data) {} }
    let size = image.bitsPerPixel / 8, row = image.bytesPerRow
    guard bounds.minX >= 0, bounds.minY >= 0, Int(bounds.maxX) <= image.width,
      Int(bounds.maxY) <= image.height, CFDataGetLength(data) >= row * (image.height - 1) + image.width * size
    else { return nil }
    var hash = SHA256()
    for y in Int(bounds.minY)..<Int(bounds.maxY) {
      hash.update(
        bufferPointer: UnsafeRawBufferPointer(
          start: start + y * row + Int(bounds.minX) * size, count: Int(bounds.width) * size))
    }
    return hash.finalize()
  }

  static func scan(
    _ window: GameWindow, band: String, timeout: Int, area: CGRect = Selection.unit,
    accurate: Bool = false, vocabulary: [String] = []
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
      // A menu or a still dialogue gives the same pixels again. Vision would only repeat itself.
      let seen = fingerprint(image, bounds).map {
        Seen(
          window: window.id, bounds: bounds, accurate: accurate, vocabulary: vocabulary, pixels: $0)
      }
      if let seen, let known = lock.withLock({ last?.seen == seen ? last?.result : nil }) {
        return known
      }
      let result = read(area, timeout: timeout, accurate: accurate, vocabulary: vocabulary)
      if let seen, let result, !result.timedOut { lock.withLock { last = (seen, result) } }
      return result
    }
  }

  /// Twice the size, for a frame without Retina pixels. Vision skips letters only a few pixels tall.
  /// A large frame is returned as it is, so that its reading takes no more time or memory.
  static func enlarged(_ image: CGImage) -> CGImage {
    let w = image.width * 2, h = image.height * 2
    guard image.width * image.height <= 1920 * 1200,
      let ctx = CGContext(
        data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { return image }
    ctx.interpolationQuality = .high
    ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
    return ctx.makeImage() ?? image
  }

  /// Reads the text of an image, with its colours.
  static func read(
    _ area: CGImage, timeout: Int, accurate: Bool, vocabulary: [String] = []
  ) -> Result? {
      guard
        var result = recognize(
          timeout: timeout, accurate: accurate, vocabulary: vocabulary,
          perform: { request in
            try VNImageRequestHandler(cgImage: enlarged(area)).perform([request])
            return (request.results ?? []).compactMap { row -> Candidate? in
              guard let hit = row.topCandidates(1).first else { return nil }
              return (hit.string, hit.confidence, row.boundingBox)
            }
          })
      else { return nil }
      if result.timedOut { return result }
      if accurate { again(area, vocabulary, &result) }
      // Vision also reads the decorations written along a side of the screen, and turns them.
      result.lines.removeAll {
        guard let box = $0["box"] as? [Double], let text = $0["text"] as? String else { return true }
        return text.count > 2 && box[3] * Double(area.height) > 1.5 * box[2] * Double(area.width)
      }
      colors(area, lines: &result.lines)
      return result
  }
}
