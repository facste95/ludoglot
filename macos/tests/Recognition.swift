import AppKit
import Vision

extension Check {
  static func checkReaderChoice() {
    let box = CGRect(x: 0.1, y: 0.2, width: 0.4, height: 0.25)
    let fast = WindowOCR.recognize(timeout: 2) { request in
      precondition(
        request.recognitionLevel == .fast, "Do not block game text on a cold accurate request")
      return [("LOAD GAME", 0.5, box), ("NOISE", 0.49, box)]
    }
    precondition(
      fast?.text == "LOAD GAME" && fast?.lines.count == 1 && fast?.box == [0.1, 0.55, 0.4, 0.25])
    let small = WindowOCR.recognize(timeout: 2, accurate: true, vocabulary: ["Revachol"]) { request in
      precondition(request.customWords == ["Revachol"])
      precondition(request.recognitionLevel == .accurate)
      return [("Small print", 0.8, box), ("Noise", 0.5, box)]
    }
    precondition(small?.text == "Small print")
    let expired = WindowOCR.recognize(timeout: 1) { _ in
      Thread.sleep(forTimeInterval: 1.05)
      return [("Late result", 1, box)]
    }
    precondition(expired?.timedOut == true)
  }

  /// Only the pixels inside the area that is read can make two frames different.
  static func checkFingerprint() {
    func frame(_ x: Int, _ y: Int) -> CGImage {
      let context = CGContext(
        data: nil, width: 101, height: 40, bitsPerComponent: 8, bytesPerRow: 0,
        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
      context.setFillColor(.white)
      // CoreGraphics counts rows from the bottom.
      context.fill(CGRect(x: x, y: 39 - y, width: 1, height: 1))
      return context.makeImage()!
    }
    let area = CGRect(x: 10, y: 5, width: 50, height: 20)
    let base = WindowOCR.fingerprint(frame(0, 0), area)
    precondition(base != nil && base == WindowOCR.fingerprint(frame(60, 5), area), "outside")
    for (x, y) in [(10, 5), (59, 24), (30, 12)] {
      precondition(base != WindowOCR.fingerprint(frame(x, y), area), "inside \(x) \(y)")
    }
    precondition(WindowOCR.fingerprint(frame(0, 0), CGRect(x: 90, y: 0, width: 50, height: 5)) == nil)
  }

  /// Small print on a frame without Retina pixels. Its boxes must still refer to that frame.
  static func checkSmallPrint() {
    checkSmallPrint("The merchant refuses to trade", points: 16, accurate: false)
    // Fast Vision can confuse "rn" with "m" even on a larger image.
    checkSmallPrint("Return to the village elder", points: 14, accurate: true)
  }

  /// The other languages of a game, whose menus are in capital letters or have no spaces.
  static func checkOtherLanguages() {
    let menus = [
      ("de", ["SPIEL LADEN", "Einstellungen", "Zurück zum Hauptmenü"]),
      ("es", ["¿Quién eres tú?", "Nueva partida"]),
      ("ja", ["ゲームを始める", "この剣は誰のものですか？"]),
      ("zh-Hans", ["开始游戏", "你从哪里来？"]),
      ("ko", ["새 게임", "당신은 누구입니까?"]),
      ("ru", ["НОВАЯ ИГРА", "Кто ты такой?"]),
      ("pl", ["Wczytaj grę", "Kim jesteś?"]),
    ]
    for (language, phrases) in menus where WindowOCR.reads(language) {
      let context = CGContext(
        data: nil, width: 1280, height: 800, bitsPerComponent: 8, bytesPerRow: 0,
        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
      context.setFillColor(CGColor(red: 0.09, green: 0.11, blue: 0.14, alpha: 1))
      context.fill(CGRect(x: 0, y: 0, width: 1280, height: 800))
      for (i, phrase) in phrases.enumerated() {
        context.textPosition = CGPoint(x: 100, y: 700 - CGFloat(i) * 120)
        let text = NSAttributedString(
          string: phrase,
          attributes: [.font: NSFont.systemFont(ofSize: 24), .foregroundColor: NSColor.white])
        CTLineDraw(CTLineCreateWithAttributedString(text), context)
      }
      let result = WindowOCR.read(
        context.makeImage()!, timeout: 90, accurate: language != WindowOCR.fast,
        language: language)
      let found = (result?.lines ?? []).compactMap { $0["text"] as? String }
      print("Other language", language, found)
      // Between "？" and "?" there is no difference for a translation.
      let same = zip(found, phrases).allSatisfy {
        $0.replacingOccurrences(of: "？", with: "?") == $1.replacingOccurrences(of: "？", with: "?")
      }
      precondition(same && found.count == phrases.count, "\(language) \(found)")
    }
  }

  private static func checkSmallPrint(_ phrase: String, points: CGFloat, accurate: Bool) {
    let size = CGSize(width: 1280, height: 800)
    func blank(_ width: Int, _ height: Int) -> CGContext {
      CGContext(
        data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    }
    let context = blank(Int(size.width), Int(size.height))
    context.setFillColor(CGColor(red: 0.09, green: 0.11, blue: 0.14, alpha: 1))
    context.fill(CGRect(origin: .zero, size: size))
    let rows = 20
    for i in 0..<rows {
      context.textPosition = CGPoint(x: 100, y: size.height - 40 - CGFloat(i) * 36)
      CTLineDraw(
        CTLineCreateWithAttributedString(
          NSAttributedString(
            string: phrase,
            attributes: [
              .font: NSFont(name: "Helvetica", size: points)!, .foregroundColor: NSColor.white,
            ])), context)
    }
    let result = WindowOCR.read(context.makeImage()!, timeout: accurate ? 90 : 10, accurate: accurate)
    let found = (result?.lines ?? []).filter { $0["text"] as? String == phrase }
    print("Small print", points, accurate ? "accurate" : "fast", found.count, "of", rows)
    precondition(found.count >= rows * 3 / 4, "small text on a frame without Retina pixels")
    let box = found.first?["box"] as? [Double] ?? [0, 0, 0, 0]
    precondition(abs(box[0] - 100 / 1280) < 0.01 && box[3] < 0.04, "position \(box)")
    let large = blank(2560, 1600).makeImage()!
    precondition(WindowOCR.enlarged(large) === large, "do not slow down a frame with enough pixels")
  }

  @MainActor static func checkDenseMenu() async throws {
    // A dense help page next to a narrow menu. The fast Vision reader often
    // returns a score of exactly 0.5 even for clearly legible menu buttons.
    let size = CGSize(width: 1120, height: 680)
    let window = NSWindow(
      contentRect: CGRect(origin: .zero, size: size), styleMask: [.borderless], backing: .buffered,
      defer: false)
    window.backgroundColor = NSColor(srgbRed: 0.06, green: 0.08, blue: 0.10, alpha: 1)
    func label(_ word: String, _ x: CGFloat, _ top: CGFloat, _ font: NSFont) {
      let label = NSTextField(labelWithString: word)
      label.textColor = .white
      label.font = font
      label.sizeToFit()
      label.setFrameOrigin(NSPoint(x: x, y: size.height - top - label.frame.height))
      window.contentView?.addSubview(label)
    }
    let buttons = ["CONTINUE", "LOAD GAME", "OPTIONS", "MAIN MENU"]
    for (i, title) in buttons.enumerated() {
      label(title, 60, 158 + CGFloat(i) * 62, .systemFont(ofSize: 31, weight: .light))
    }
    for i in 0..<18 {
      label("Controls for item \(i+1)", 388, 50 + CGFloat(i) * 32, .systemFont(ofSize: 15))
      label(
        "Read the instructions for task \(i+1).", 720, 50 + CGFloat(i) * 32,
        NSFont(name: "Georgia", size: 16)!)
    }
    window.center()
    window.orderFrontRegardless()
    defer { window.orderOut(nil) }
    try await pause(0.25)
    let game = GameWindow(
      id: CGWindowID(window.windowNumber), pid: getpid(), owner: "Test", title: "",
      frame: window.frame, bundle: "Test")
    for band in ["whole", "custom"] {
      let crop = CGRect(x: 0.025, y: 0.2, width: 0.29, height: 0.44)
      let start = Date()
      let result = await Task.detached(priority: .userInitiated) {
        WindowOCR.scan(game, band: band, timeout: 3, area: crop)
      }.value
      guard let result, !result.timedOut else { preconditionFailure("Dense menu timed out") }
      print("Dense", band, result.lines.count, Date().timeIntervalSince(start))
      for button in buttons {
        precondition(result.lines.contains { $0["text"] as? String == button }, button)
      }
      precondition(
        (band == "whole" && result.lines.count >= 30)
          || (band == "custom" && result.lines.count == buttons.count))
      guard let line = result.lines.first(where: { $0["text"] as? String == "LOAD GAME" }),
        let box = line["box"] as? [Double]
      else { preconditionFailure("Missing position") }
      let top = band == "whole" ? box[1] : crop.minY + box[1] * crop.height
      precondition(abs(top - 220 / size.height) < 0.04)
      precondition((line["background"] as? String)?.count == 7, "flat background without an image")
    }
    // The same pixels are not read twice, and one changed word is.
    func again() async -> (WindowOCR.Result?, TimeInterval) {
      let start = Date()
      let result = await Task.detached(priority: .userInitiated) {
        WindowOCR.scan(game, band: "whole", timeout: 3)
      }.value
      return (result, Date().timeIntervalSince(start))
    }
    let first = await again()
    let second = await again()
    precondition(second.0?.text == first.0?.text && second.0?.lines.count == first.0?.lines.count)
    print("Still frame", first.1, "then", second.1)
    let added = NSTextField(labelWithString: "OPEN THE DOOR")
    added.font = .boldSystemFont(ofSize: 20)
    added.textColor = .white
    added.frame = NSRect(x: 40, y: 20, width: 300, height: 30)
    window.contentView?.addSubview(added)
    window.display()
    try await pause(0.25)
    let changed = await again()
    precondition(changed.0?.text.contains("OPEN THE DOOR") == true, "a changed frame is read again")
  }
}

extension Check {
  /// Vision sometimes writes `case?"` as "caseạii", in a short row or at the end of a long one.
  static func checkGarble() {
    for (read, right) in [
      "caseạii": "case", "mysterious caseiẠạẠi": "mysterious case",
      "1. -¿ẠI was thinking": "1. - \"I was thinking", "answering:ỊiNo, it's": "answering: \"No, it's",
    ] {
      precondition(WindowOCR.withoutGarble(read) == right, "\(WindowOCR.withoutGarble(read) ?? "")")
    }
    for good in ["case?\"", "KIM KITSURAGI", "Café"] {
      precondition(WindowOCR.withoutGarble(good) == nil, good)
    }
    for (read, right) in [
      "mysterious.ii\"": "mysterious.\"", "mysterious\"?i": "mysterious?\"",
      "EMPIRE [Easy: Success| - There's": "EMPIRE [Easy: Success] - There's",
      "Wait...": "Wait...", "Hawaii": "Hawaii", "Use [E] | [F]": "Use [E] | [F]",
    ] {
      precondition(WindowOCR.tidy(read) == right, WindowOCR.tidy(read))
    }
    for (read, right) in [
      "Dead7 How can you be dead7": "Dead7 How can you be dead?",
      "You're thinking, aren't you?7": "You're thinking, aren't you?", "Are you a poet7?": "Are you a poet?",
      "Is it 7?": "Is it 7?", "Only 17?": "Only 17?",
      "And what do you want7 Nothing.": "And what do you want? Nothing.",
      "Area7": "Area7", "Open level7 first": "Open level7 first", "It costs 7": "It costs 7",
      "Go to Area7": "Go to Area7", "Race against Player7": "Race against Player7",
      "Check the code X7!": "Check the code X7!", "Is this Area7": "Is this Area7",
      "Go down to level7": "Go down to level7", "Wo ist level7?": "Wo ist level7?",
      "Area7 What do you want?": "Area7 What do you want?",
    ] {
      precondition(WindowOCR.asking(read) == right, WindowOCR.asking(read))
    }
    var result = WindowOCR.recognize(timeout: 1, accurate: true) { _ in
      [("Would you say this is a", 1, CGRect(x: 0, y: 0.6, width: 0.5, height: 0.1)),
       ("caseạii", 0.3, CGRect(x: 0, y: 0.4, width: 0.1, height: 0.1)),
       ("1. - I was thinking something", 0.5, CGRect(x: 0, y: 0.4, width: 0.5, height: 0.1)),
       ("CVIL I", 0.5, CGRect(x: 0, y: 0.4, width: 0.1, height: 0.1))]
    }!
    precondition(result.lines.count == 1 && result.doubts.map(\.sure) == [true, false])
    precondition(result.doubts.first?.start == "case")
    precondition(abs(result.box[3] - 0.3) < 0.001, "\(result.box)")
    // An empty picture cannot say more, so the part that was right stays.
    let blank = CGContext(
      data: nil, width: 400, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    WindowOCR.again(blank.makeImage()!, [], &result)
    precondition(result.lines.last?["text"] as? String == "case", "\(result.lines)")
  }

  @MainActor static func checkRowBounds() {
    let rows = [90, 144, 120].enumerated().map { n, w in
      CGRect(x: 40, y: n * 30, width: w, height: 20)
    }
    precondition(TranslationCanvas.columnAlignment(rows[1], in: rows) == "left")
    precondition(TranslationCanvas.columnAlignment(rows[1], in: [rows[1]]) == nil)
    let long = "Apri il cancello e consegna le chiavi alla guardia."
    let view = TranslationCanvas(frame: CGRect(x: 0, y: 0, width: 320, height: 600))
    view.blocks = (0..<20).map { i in
      ["text": long, "box": [0.25, Double(i) / 20, 0.5, 0.04]] as Message
    }
    func alpha(_ bitmap: NSBitmapImageRep, _ x: Int, _ y: Int) -> CGFloat {
      bitmap.colorAt(x: x, y: y)!.alphaComponent
    }
    let rowsImage = drawing(view)
    for i in 0..<20 {
      let y = i * 30 + 12
      precondition(
        alpha(rowsImage, 79, y) == 0 && alpha(rowsImage, 240, y) == 0
          && alpha(rowsImage, 160, y) == 1)
      precondition(alpha(rowsImage, 160, y + 15) == 0, "translation leaked between lines")
    }
    view.blocks = [["text": "Test", "box": [0.0, 0.0, 1.0, 1.0],
      "style": ["background": "#552277", "opacity": 40] as Message]]
    precondition(abs(alpha(drawing(view), 10, 10) - 0.4) < 0.01, "background opacity")
  }

  /// What the overlay would put on screen, without showing any window.
  @MainActor static func drawing(_ view: TranslationCanvas, density: Int = 1) -> NSBitmapImageRep {
    let size = view.bounds.size
    let bitmap = NSBitmapImageRep(
      bitmapDataPlanes: nil, pixelsWide: Int(size.width) * density, pixelsHigh: Int(size.height) * density,
      bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
      colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    let context = NSGraphicsContext(bitmapImageRep: bitmap)!
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(cgContext: context.cgContext, flipped: true)
    context.cgContext.scaleBy(x: CGFloat(density), y: CGFloat(density))
    context.cgContext.translateBy(x: 0, y: size.height)
    context.cgContext.scaleBy(x: 1, y: -1)
    view.draw(view.bounds)
    return bitmap
  }

  /// A larger text is a share of the one of the game, and keeps its proportions and its space.
  @MainActor static func checkTextSize() {
    checkPanelRows()
    checkPanelWord()
    checkLabelWidth()
    checkMenuSizes()
    checkInventorySize()
    func saved(_ style: Message) -> NSDictionary { BaseStyle(style).json as NSDictionary }
    precondition(saved(["scale": 150]) == ["scale": 150], "\(saved(["scale": 150]))")
    precondition(saved(["scale": 100]) == [:] && saved(["scale": 900]) == [:])
    precondition(saved(["size": 24]) == ["size": 24], "a fixed size of an older profile")

    let view = TranslationCanvas(frame: CGRect(x: 0, y: 0, width: 400, height: 400))
    /// The rows of the drawing with letters, for a word alone in the space it may take.
    func letters(_ line: Double, room: Double, scale: Int?) -> [Int] {
      var style: Message = ["background": "#000000", "color": "#ffffff"]
      if let scale { style["scale"] = scale }
      view.blocks = [
        ["text": "HHH", "box": [0.1, 0.1, 0.8, line], "line": line, "rows": 2, "room": room,
          "style": style] as Message
      ]
      let image = drawing(view)
      return (0..<400).filter { y in
        (0..<400).contains { x in image.colorAt(x: x, y: y)!.redComponent > 0.5 }
      }
    }
    let title = letters(0.1, room: 0.5, scale: nil).count
    let body = letters(0.05, room: 0.5, scale: nil).count
    for scale in [150, 200] {
      for (line, plain) in [(0.1, title), (0.05, body)] {
        let larger = letters(line, room: 0.5, scale: scale).count
        precondition(abs(larger - plain * scale / 100) <= 2, "\(scale)%: \(plain), then \(larger)")
      }
    }
    let tight = letters(0.05, room: 0.06, scale: 200)
    precondition(tight.count >= body && tight.last! < 64, "it covers its neighbour \(tight)")
  }

  /// Count the separate bands of ink, regardless of the font or the gaps between rows.
  @MainActor static func panelRows(_ body: String, scale: Int, density: Int) -> Int {
    let view = TranslationCanvas(frame: CGRect(x: 0, y: 0, width: 400, height: 400))
    view.panels = [
      ["box": [0.1, 0.1, 0.525, 0.4], "room": 0.85, "count": 2, "style": ["scale": scale]]
    ]
    view.blocks = [
      ["panel": 0, "box": [0.1, 0.1, 0.5, 0.05], "text": "Spada del guardiano",
        "style": ["color": "#ff0000", "customInk": true] as Message],
      ["panel": 0, "box": [0.1, 0.25, 0.5, 0.2], "line": 0.04, "rows": 4, "text": body],
    ]
    let image = drawing(view, density: density)
    var title = false
    var bands = 0
    var previous = false
    for y in 0..<image.pixelsHigh {
      let ink = (40 * density..<255 * density).contains { x in
        let pixel = image.colorAt(x: x, y: y)!
        if pixel.redComponent > 0.5 && pixel.greenComponent < 0.2 { title = true }
        return pixel.greenComponent > 0.5
      }
      if ink && !previous { bands += 1 }
      previous = ink
    }
    precondition(title, "missing title")
    return bands
  }

  @MainActor static func checkPanelRows() {
    for density in [1, 2] {
      for scale in [125, 150] {
        let rows = panelRows("Una lama\nforgiata\nnel fuoco\nantico", scale: scale, density: density)
        precondition(rows == 4, "\(scale)% at \(density)x drew only \(rows) rows")
      }
    }
    // Rows that AppKit breaks by itself were lost on a screen that is not Retina.
    let long = "Una lama forgiata nel nord, luminosa quando il pericolo si avvicina."
    let drawn = [1, 2].map { panelRows(long, scale: 200, density: $0) }
    precondition(drawn[0] == drawn[1] && drawn[0] > 1, "rows at 1x and 2x: \(drawn)")
  }

  @MainActor static func checkPanelWord() {
    let word = "straordinariamente"
    let plain = panelRows(word, scale: 100, density: 2)
    let larger = panelRows(word, scale: 200, density: 2)
    precondition(plain == 1 && larger == 1, "split word: \(plain), then \(larger) rows")
    // Japanese has no spaces, and a very long word is already split at 100%.
    for text in ["港の灯台は何年も空き家だが、毎晩あかりが灯っている。", "Il Donaudampfschifffahrtsgesellschaftskapitän ti aspetta"] {
      let rows = [100, 200].map { panelRows(text, scale: $0, density: 2) }
      precondition(rows[1] > rows[0], "\(text) does not grow: \(rows)")
    }
  }

  @MainActor static func checkLabelWidth() {
    let view = TranslationCanvas(frame: CGRect(x: 0, y: 0, width: 400, height: 400))
    for scale in [150, 200] {
      view.blocks = [
        ["text": "Riconoscimenti", "box": [0.25, 0.1, 0.34, 0.065], "sides": [0.25, 0.9],
          "room": 0.085, "style": ["scale": scale]]
      ]
      let image = drawing(view)
      let width = (0..<400).filter { image.colorAt(x: $0, y: 50)!.alphaComponent > 0.5 }.count
      let ink = (0..<400).filter { x in
        (40..<74).contains { y in image.colorAt(x: x, y: y)!.redComponent > 0.5 }
      }
      let span = ink.last! - ink.first! + 1
      precondition(width <= max(136, span + 12), "\(scale)% took \(width) for \(span) points of ink")
    }
  }

  @MainActor static func checkMenuSizes() {
    let view = TranslationCanvas(frame: CGRect(x: 0, y: 0, width: 400, height: 400))
    view.blocks = [
      ["text": "HHH", "box": [0.2, 0.0, 0.3, 0.065], "room": 0.085, "style": ["scale": 200]],
      ["text": "HHH", "box": [0.2, 0.085, 0.5, 0.065], "room": 0.2, "style": ["scale": 200]],
    ]
    let two = drawing(view)
    func inked(_ y: Int) -> Bool { (0..<400).contains { two.colorAt(x: $0, y: y)!.redComponent > 0.5 } }
    let pair = [(0..<34).filter(inked).count, (34..<120).filter(inked).count]
    precondition(pair[0] > 0 && abs(pair[0] - pair[1]) <= 1, "two entries: \(pair)")
    for scale in [100, 200] {
      view.blocks = (0..<5).map { i in
        let width = 0.4 + Double(i) * 0.05
        return ["text": "HHH", "box": [0.5 - width / 2, Double(i * 34) / 400, width, 0.065],
          "room": i == 4 ? 0.2 : 0.085, "style": ["scale": scale]] as Message
      }
      let image = drawing(view)
      let heights = (0..<5).map { i -> Int in
        let end = i == 4 ? 216 : (i + 1) * 34
        return (i * 34..<end).filter { y in
          (120..<280).contains { x in image.colorAt(x: x, y: y)!.redComponent > 0.5 }
        }.count
      }
      precondition(heights.min()! > 0 && heights.max()! - heights.min()! <= 1, "\(scale)%: \(heights)")
    }
  }

  @MainActor static func checkInventorySize() {
    let view = TranslationCanvas(frame: CGRect(x: 0, y: 0, width: 400, height: 400))
    func letters(_ scale: Int) -> Int {
      view.blocks = [
        ["text": "HHH", "box": [0.1, 0.1, 0.25, 0.065], "room": 0.085, "style": ["scale": scale]],
        ["text": "Riconoscimenti", "box": [0.1, 0.2, 0.25, 0.065], "style": ["scale": scale]],
      ]
      let image = drawing(view)
      return (40..<74).filter { y in
        (40..<140).contains { x in image.colorAt(x: x, y: y)!.redComponent > 0.5 }
      }.count
    }
    precondition(letters(200) >= letters(100), "a tight cell shrank its neighbour below 100%")
  }

  /// A paragraph keeps the size of the original, then uses the free space, then gets smaller.
  @MainActor static func checkParagraphs() {
    let sentence = "Apri il cancello e consegna le chiavi alla guardia prima di notte. "
    func fit(_ text: String, rows: Int, height: CGFloat, room: CGFloat) -> TranslationCanvas.Fit {
      TranslationCanvas.fit(
        text, wanted: 18, width: 300, height: height, room: room, rows: rows,
        font: { .systemFont(ofSize: $0, weight: .medium) })
    }
    let short = fit("Apri il cancello.", rows: 2, height: 50, room: 200)
    precondition(short.size == 18 && short.height == 50 && short.pages.count == 1)
    let grown = fit(sentence, rows: 2, height: 30, room: 200)
    precondition(grown.size == 18 && grown.height > 30 && grown.height <= 200, "\(grown)")
    let smaller = fit(sentence, rows: 2, height: 30, room: 38)
    precondition(smaller.size < 18 && smaller.height <= 38 && smaller.pages.count == 1, "\(smaller)")
    let entry = fit("Impostazioni avanzate della partita online", rows: 1, height: 20, room: 60)
    precondition(entry.size < 18 && entry.height == 20, "one line first \(entry)")
    let text = String(repeating: sentence, count: 20)
    let paragraph = NSAttributedString(string: text, attributes: [.font: NSFont.systemFont(ofSize: 10)])
    let pages = TranslationCanvas.split(paragraph, width: 120, height: 45)
    precondition(pages.count > 1 && pages.map { paragraph.attributedSubstring(from: $0).string }.joined() == text)
    let long = fit(text, rows: 2, height: 30, room: 60)
    precondition(long.pages.count > 1 && long.height <= 60 && long.size >= 13)
    precondition(
      long.pages.map { (text as NSString).substring(with: $0) }.joined() == text, "nothing lost")
  }
}
