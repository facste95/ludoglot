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

  /// The fast recognizer reads few languages, and confuses the letters with a sign: "Zuriick".
  static let fast = "en"
  private static let supported: [String] = {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    return (try? request.supportedRecognitionLanguages()) ?? ["en-US"]
  }()
  /// The name that Vision gives to a language: "ja-JP" for "ja".
  private static func identifier(_ language: String) -> String? {
    supported.first { $0 == language || $0.hasPrefix(language + "-") }
  }
  /// Older versions of macOS read fewer languages.
  static func reads(_ language: String) -> Bool { identifier(language) != nil }
  /// The languages whose own letters are not the ones that `withoutGarble` removes.
  private static let plain: Set = ["en", "fr", "it", "de", "pt", "nl", "pl", "tr"]

  static func recognize(
    timeout: Int, accurate: Bool = false, vocabulary: [String] = [], language: String = "en",
    perform: (VNRecognizeTextRequest) throws -> [Candidate]
  ) -> Result? {
    // Starting the accurate recognizer can also block fast requests in the same process.
    // Use only one recognizer per frame. Fast assigns 0.5 even to clear game controls.
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = accurate ? .accurate : .fast
    request.recognitionLanguages = [identifier(language) ?? "en-US"]
    request.usesLanguageCorrection = true
    request.customWords = vocabulary
    let end = ProcessInfo.processInfo.systemUptime + Double(timeout)
    let timer = DispatchWorkItem { request.cancel() }
    DispatchQueue.global().asyncAfter(deadline: .now() + Double(timeout), execute: timer)
    defer { timer.cancel() }
    do {
      let hits = try perform(request)
      guard ProcessInfo.processInfo.systemUptime <= end else { return Result(timedOut: true) }
      return result(hits, accurate: accurate, language: language)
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
    asking(text)
      .replacingOccurrences(
        of: "[\"”]?([.?!])[\"”]?[il]{1,2}[\"”]?$", with: "$1\"", options: .regularExpression)
      .replacingOccurrences(
        of: "(\\[[^\\[\\]|]{2,40})\\|", with: "$1]", options: .regularExpression)
  }

  private static let asks = "(who|what|when|where|why|how|which)(['’](s|re|d|ll))?"
  private static let inverts =
    "(is|are|am|was|were|do|does|did|have|has|had|can|could|will|would|should|may)(n['’]t)?"

  /// The recognizer reads a small question mark as a 7, alone or beside the right sign:
  /// `How can you be dead7`, `aren't you?7`. Only the end of an English question changes, because
  /// `Go to Area7` and `the code X7` are right.
  static func asking(_ text: String) -> String {
    // The question starts the row, or follows a sign or another 7, and does not end with a name.
    let question =
      "((?:^|[.,?!…:;\"“”‘(—–7-])\\s*(?i:(?:(?:and|but|so|then|well|or) )?(?:\(asks)|\(inverts)) )"
      + "[^.?!7]*?(?<![\\p{L}\\p{N}])\\p{Ll}{2,30})7"
    let rules = [
      ("(?<=\\?)7(?=[\"”’')]?(\\s|$))", ""),
      (question + "(?=\\?)", "$1"),
      (question + "(?=[\"”’')]?($|\\s+[\"“‘'(]?\\p{Lu}))", "$1?"),
    ]
    return rules.reduce(text) { row, rule in
      row.replacingOccurrences(of: rule.0, with: rule.1, options: .regularExpression)
    }
  }

  /// Reads these rows again, each one alone. A sentence would lose its last word, or gain a wrong one.
  static func again(
    _ image: CGImage, _ vocabulary: [String], _ result: inout Result, language: String = "en"
  ) {
    let whole = CGRect(x: 0, y: 0, width: image.width, height: image.height)
    for (start, sure, box) in result.doubts.prefix(8) {
      let row = CGRect(x: box.minX, y: 1 - box.maxY, width: box.width, height: box.height)
      let place = row.scaled(to: whole.size)
      var text = sure ? start : ""
      // The result changes with the margins.
      for (across, down) in [(1.0, 0.3), (0.6, 0.15), (0.2, 0.1)] {
        let part = place.insetBy(dx: -place.height * across, dy: -place.height * down).integral
        guard let crop = image.cropping(to: part.intersection(whole)) else { continue }
        let found = recognize(
          timeout: 2, accurate: true, vocabulary: vocabulary, language: language
        ) { request in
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
  static func warm(_ language: String) {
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
    request.recognitionLanguages = [identifier(language) ?? "en-US"]
    try? VNImageRequestHandler(cgImage: image).perform([request])
  }

  private static func result(
    _ hits: [Candidate], accurate: Bool, language: String
  ) -> Result {
    let checked = accurate && plain.contains(language)
    // A clear label in another language, such as "設定" or "Réessayer", often gets no more than 0.5.
    let threshold: Float = accurate && language == fast ? 0.7 : 0.5
    var result = Result()
    var frame = CGRect.null
    for hit in hits {
      let b = hit.box.intersection(Selection.unit)
      guard !b.isEmpty else { continue }
      let good = checked ? withoutGarble(hit.text) : nil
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
        "text": checked ? tidy(hit.text) : plain.contains(language) ? asking(hit.text) : hit.text,
        "box": [b.minX, 1 - b.maxY, b.width, b.height] as [Double],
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

  private static func far(_ a: [Int], _ b: [Int]) -> Int {
    max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))
  }
  private static func median(_ colors: [[Int]]) -> [Int] {
    (0..<3).map { channel in colors.map { $0[channel] }.sorted()[colors.count / 2] }
  }
  private static func alike(_ color: [Int], _ samples: [[Int]], within limit: Int = 24) -> Int {
    samples.reduce(0) { $0 + (far($1, color) <= limit ? 1 : 0) }
  }
  private static func contrast(_ a: [Int], _ b: [Int]) -> Double {
    func luminance(_ c: [Int]) -> Double {
      zip(c, [0.2126, 0.7152, 0.0722]).reduce(0) {
        let v = Double($1.0) / 255
        return $0 + $1.1 * (v <= 0.04045 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4))
      }
    }
    let both = [luminance(a), luminance(b)].sorted()
    return (both[1] + 0.05) / (both[0] + 0.05)
  }

  /// The colours of the scenery around a row, 6 across and 2 down, measured as in region.py.
  private struct Scenery {
    let background: [Int]
    let ink: [Int]?
    let row: CGRect
    let pixels: UnsafePointer<UInt8>
    let width: Int, height: Int

    /// Samples of the row, or of the space above and below it at some distances, for each of the 12 parts.
    /// Whole pixels, because half a pixel can fall on the border of a button.
    private func samples(beside gaps: [Int] = []) -> [[[Int]]] {
      let top = Int(row.minY), bottom = Int(row.maxY.rounded(.up))
      return (0..<12).map { i in
        let below = i >= 6
        let ys = gaps.isEmpty
          ? (0..<4).map { Int(row.minY + row.height * (CGFloat(below ? 4 : 0) + CGFloat($0) + 0.5) / 8) }
          : gaps.map { below ? bottom + $0 : top - 1 - $0 }
        return ys.filter { $0 >= 0 && $0 < height }.flatMap { y in
          (0..<8).map { column in
            let x = Int(row.minX + row.width * (CGFloat(i % 6) + (CGFloat(column) + 0.5) / 8) / 6)
            let at = 4 * (y * width + min(width - 1, x))
            return (0..<3).map { Int(pixels[at + $0]) }
          }
        }
      }
    }

    /// Whether the letters of a short bold word cover more than what is behind them.
    /// They end with their row, while a background goes on around it.
    var isInverted: Bool {
      guard let ink else { return false }
      let edge = samples(beside: [max(1, Int(row.height) / 12)]).flatMap { $0 }
      return !edge.isEmpty && 4 * WindowOCR.alike(ink, edge) >= 3 * edge.count
        && WindowOCR.alike(background, edge) == 0
    }

    /// Nil on a uniform background.
    func shades() -> [[Int]]? {
      guard row.width >= 6, row.height >= 2 else { return nil }
      // An outline or a shadow is thinner than these.
      let outside = samples(beside: [max(3, Int(row.height) / 6), max(4, Int(row.height) / 4)])
      let all = outside.flatMap { $0 }
      let same = WindowOCR.alike(background, all)
      if !all.isEmpty && WindowOCR.alike(background, all, within: 3) == all.count { return nil }
      let rims = outside.map { part -> [Int]? in
        guard !part.isEmpty else { return nil }
        let shade = WindowOCR.median(part)
        return 3 * WindowOCR.alike(shade, part) >= 2 * part.count ? shade : nil
      }
      // The background is only beside the letters. It can be their outline.
      var found = !all.isEmpty && 20 * same < all.count ? outlined(rims) : nil
      if found == nil { found = zip(samples(), rims).map { shade($0, $1) } }
      guard let found, !found.allSatisfy({ $0.map { WindowOCR.far($0, background) <= 3 } ?? true })
      else { return nil }
      return found.indices.map { found[$0] ?? found[($0 + 6) % 12] ?? background }
    }

    /// The scenery behind outlined letters. The outline hides it inside the row.
    private func outlined(_ rims: [[Int]?]) -> [[Int]?]? {
      let edges = samples(beside: [max(1, Int(row.height) / 12)])
      // The scenery reaches the letters, while a button goes on a little around them.
      let known = rims.indices.filter { i in
        guard let rim = rims[i], 4 * WindowOCR.alike(rim, edges[i]) >= edges[i].count else { return false }
        return ink.map { WindowOCR.far(rim, $0) > 24 } ?? true
      }
      guard known.count >= 6 else { return nil }
      func away(_ a: Int, _ b: Int) -> Int { 2 * abs(a / 6 - b / 6) + abs(a % 6 - b % 6) }
      return rims.indices.map { i in rims[known.min { away($0, i) < away($1, i) }!] }
    }

    /// The colour of the scenery in one part, or nil if only letters are visible.
    private func shade(_ part: [[Int]], _ rim: [Int]?) -> [Int]? {
      // Letters can cover most of a part, so a quarter of it is enough to recognise the background.
      let near = part.filter { WindowOCR.far($0, background) <= 24 }
      if !near.isEmpty && 4 * near.count >= part.count { return WindowOCR.median(near) }
      if let rim, WindowOCR.far(rim, background) <= 24 { return rim }
      let samples = part.filter { color in
        ink.map { WindowOCR.far(color, background) < WindowOCR.far(color, $0) } ?? true
      }
      // A border, an icon or another row near the text does not go on among its letters.
      if let rim, 10 * WindowOCR.alike(rim, samples) >= part.count,
        !(ink.map { isBlend(rim, $0) } ?? false)
      {
        return rim
      }
      guard samples.count >= 3 else { return nil }
      // The blurred borders of the letters have many colours, while scenery has a main one.
      let main = WindowOCR.median(samples)
      let count = WindowOCR.alike(main, samples)
      if let ink, isBlend(main, ink) { return 2 * count >= part.count ? main : nil }
      return 3 * count >= samples.count ? main : nil
    }

    /// Tell whether a colour can be the blurred border of a letter.
    private func isBlend(_ color: [Int], _ ink: [Int]) -> Bool {
      let widest = (0..<3).max { abs(ink[$0] - background[$0]) < abs(ink[$1] - background[$1]) }!
      let range = ink[widest] - background[widest]
      guard range != 0 else { return false }
      let share = Double(color[widest] - background[widest]) / Double(range)
      let mix = (0..<3).map { background[$0] + Int((Double(ink[$0] - background[$0]) * share).rounded()) }
      return share > 0 && share < 1 && WindowOCR.far(color, mix) <= 24
    }
  }

  // Measure side space on the original pixels. A vertical change can be an
  // icon, a button border or artwork even if Vision found no text there.
  // Tell also where something stands on each side, as in region.py.
  private static func clearance(
    _ row: CGRect, _ base: [Int], _ pixels: UnsafePointer<UInt8>, _ width: Int, _ height: Int
  ) -> (sides: [Double], things: [Double?]) {
    let ys = (1...7).map { min(height - 1, max(0, Int(row.minY + row.height * CGFloat($0) / 8))) }
    /// Compare a column of pixels with another one, or with the background.
    func differs(_ x: Int, from other: Int? = nil) -> Bool {
      var changes = 0
      for y in ys {
        let at = 4 * (y * width + x)
        var change = 0
        for channel in 0..<3 {
          let behind = other.map { Int(pixels[4 * (y * width + $0) + channel]) } ?? base[channel]
          change = max(change, abs(Int(pixels[at + channel]) - behind))
        }
        changes += change >= 85 ? 2 : (change >= 36 ? 1 : 0)
        if changes >= 3 { return true }
      }
      return false
    }
    func edge(_ start: Int, _ step: Int) -> (Double, Double?) {
      var free: Double?
      for distance in 0..<min(360, max(12, Int(8 * row.height))) {
        let x = start + step * distance
        if x < 0 || x >= width { break }
        if free == nil && !differs(x) { continue }
        let place = Double(min(width, max(0, x - step * 2))) / Double(width)
        // A picture behind the text changes slowly, while a thing has a border.
        let border = differs(
          min(width - 1, max(0, x - 2 * step)), from: min(width - 1, max(0, x + 2 * step)))
        // Closer than this it can be an outline or the last letter of the text.
        let apart = Double(distance + 2) >= 0.35 * row.height
        if free == nil {
          free = place
          if border && !apart { break }
        }
        if border && apart { return (free!, place) }
      }
      return (free ?? (step < 0 ? 0 : 1), nil)
    }
    let before = edge(Int(row.minX) - 3, -1), after = edge(Int(ceil(row.maxX)) + 2, 1)
    return ([before.0, after.0], [before.1, after.1])
  }

  // The pixels never leave this scan.
  static func colors(_ image: CGImage, lines: inout [Message]) {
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
      guard var background = background(
        of: row.insetBy(dx: -4, dy: -3).intersection(bounds), pixels: pixels, width: w)
      else { continue }
      func hex(_ c: [Int]) -> String { String(format: "#%02x%02x%02x", c[0], c[1], c[2]) }
      func scenery(_ background: [Int], _ ink: [Int]?) -> Scenery {
        Scenery(
          background: background, ink: ink, row: row.intersection(bounds), pixels: pixels, width: w, height: h)
      }
      var ink = ink(in: row.intersection(bounds), on: background, pixels: pixels, width: w)
      if let letters = ink, scenery(background, letters).isInverted { (background, ink) = (letters, background) }
      lines[i]["background"] = hex(background)
      let beside = clearance(row, background, pixels, w, h)
      lines[i]["clearance"] = beside.sides
      if beside.things.contains(where: { $0 != nil }) {
        lines[i]["things"] = beside.things.map { $0.map { $0 as Any } ?? NSNull() }
      }
      if let ink { lines[i]["ink"] = hex(ink) }
      // A colour so close to the background is scenery, because letters must be readable.
      let letters = ink.flatMap { contrast($0, background) >= 2 ? $0 : nil }
      if let shades = scenery(background, letters).shades() { lines[i]["shades"] = shades.map(hex) }
    }
  }

  /// What the last reading depends on: the pixels, reduced to a fingerprint, and the options.
  private struct Seen: Equatable {
    let window: CGWindowID
    let bounds: CGRect
    let accurate: Bool
    let vocabulary: [String]
    let language: String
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
    accurate: Bool = false, vocabulary: [String] = [], language: String = "en"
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
          window: window.id, bounds: bounds, accurate: accurate, vocabulary: vocabulary,
          language: language, pixels: $0)
      }
      if let seen, let known = lock.withLock({ last?.seen == seen ? last?.result : nil }) {
        return known
      }
      let result = read(
        area, timeout: timeout, accurate: accurate, vocabulary: vocabulary, language: language)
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
    _ area: CGImage, timeout: Int, accurate: Bool, vocabulary: [String] = [],
    language: String = "en"
  ) -> Result? {
      guard
        var result = recognize(
          timeout: timeout, accurate: accurate, vocabulary: vocabulary, language: language,
          perform: { request in
            try VNImageRequestHandler(cgImage: enlarged(area)).perform([request])
            return (request.results ?? []).compactMap { row -> Candidate? in
              guard let hit = row.topCandidates(1).first else { return nil }
              return (hit.string, hit.confidence, row.boundingBox)
            }
          })
      else { return nil }
      if result.timedOut { return result }
      if accurate { again(area, vocabulary, &result, language: language) }
      // Vision also reads the decorations written along a side of the screen, and turns them.
      result.lines.removeAll {
        guard let box = $0["box"] as? [Double], let text = $0["text"] as? String else { return true }
        return text.count > 2 && box[3] * Double(area.height) > 1.5 * box[2] * Double(area.width)
      }
      colors(area, lines: &result.lines)
      return result
  }
}
