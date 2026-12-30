import SwiftUI

struct BaseStyle: Equatable {
  var color: String?
  var background: String?
  var opacity = 100
  var font = "sans"
  /// Zero follows the size of the original text.
  var size = 0
  var scale = 100

  init(_ data: Message = [:]) {
    color = data["color"] as? String
    background = data["background"] as? String
    opacity = max(0, min(100, data["opacity"] as? Int ?? 100))
    if let name = data["font"] as? String, ["serif", "mono", "legible"].contains(name) {
      font = name
    }
    if let fixed = data["size"] as? Int, (8...80).contains(fixed) {
      size = fixed
    } else if let percent = data["scale"] as? Int, (101...200).contains(percent) {
      scale = percent
    }
  }

  var json: Message {
    var values: Message = [:]
    if let color { values["color"] = color }
    if let background { values["background"] = background }
    if opacity < 100 { values["opacity"] = opacity }
    if font != "sans" { values["font"] = font }
    if size > 0 {
      values["size"] = size
    } else if (101...200).contains(scale) {
      values["scale"] = scale
    }
    return values
  }
}

struct Extras {
  var baseStyle = BaseStyle()
  var story = ["context"]
  static func pace(_ name: String, remote: Bool) -> [String: [Int]] {
    let fast = name == "fast"
    let eco = name == "eco"
    return [
      "ocr": [fast ? 150 : eco ? 1000 : 350, 8],
      "translation": [
        fast ? 0 : eco ? 1500 : remote ? 1000 : 0, remote ? 90 : 30,
      ],
      "analysis": [fast ? 1500 : eco ? 15000 : 4000, 60],
    ]
  }
  var timing = pace("balanced", remote: false)
  mutating func changeProvider(fromRemote: Bool, preset: String?) {
    if let preset {
      timing["translation"] = Self.pace(preset, remote: !fromRemote)["translation"]
      return
    }
    if timing["translation"] == (fromRemote ? [1000, 60] : [0, 25]) {
      timing["translation"] = Self.pace("balanced", remote: !fromRemote)["translation"]
    }
  }
  var json: Message { ["baseStyle": baseStyle.json, "story": story, "display": "replace", "timing": timing] }
  mutating func restore(_ data: Message) {
    baseStyle = BaseStyle(data["baseStyle"] as? Message ?? [:])
    story = data["story"] as? [String] ?? story
    if let pairs = data["timing"] as? [String: [Int]] {
      for (key, value) in pairs where value.count == 2 { timing[key] = value }
    }
  }
}

extension MacState {
  /// Hy-MT3 and Google cannot read notes, so the context model checks their dialogue with them.
  var checksDialogue: Bool {
    translation.google
      || translation.provider == "local" && translation.model == "hy-mt3"
  }

  /// The preset automatic reading would use, whether or not it is on.
  var activePreset: String? {
    ["balanced", "fast", "eco"].first { name in
      let pace = Extras.pace(name, remote: translation.remote)
      return timingRows.allSatisfy { extras.timing[$0.key] == pace[$0.key] }
    }
  }

  /// The single reading choice: "manual", a preset, or "custom" for edited times.
  /// Manual keeps every time, so automatic reading can resume with them.
  var reading: String {
    get { manual ? "manual" : onInput ? "input" : activePreset ?? "custom" }
    set {
      guard newValue != reading else { return }
      if manual != (newValue == "manual") { manual.toggle() }
      if onInput != (newValue == "input") { onInput.toggle() }
      if !["manual", "input", "custom"].contains(newValue) { preset(newValue) }
    }
  }

  var timingRows: [(key: String, title: String, showInterval: Bool)] {
    var rows = [("ocr", "OCR", !manual && !onInput), ("translation", "Translation", true)]
    if !["off", "joint"].contains(effectiveAnalysis.provider),
      extras.story.contains(where: { $0 != "autoAdd" })
    {
      rows.append(("analysis", "Context", true))
    }
    return rows
  }
}

/// What the context model does beside translating.
@MainActor struct ContextOptions: View {
  @ObservedObject var state: MacState
  private let choices = [
    (
      "context", "Remember the dialogue",
      "Keeps short notes on who is present and what is happening, so the next lines are translated with the right meaning and tone. Forgotten when you stop."
    ),
    (
      "suggest", "Suggest names",
      "Looks for characters and places and proposes their translation. Nothing changes until you accept one in Glossary."
    ),
    (
      "autoAdd", "Accept names automatically",
      "Saves them in Glossary without asking you. They only advise the model, while your own rules are always followed."
    ),
  ]

  var body: some View {
    ForEach(choices, id: \.0) { key, title, detail in
      Toggle(isOn: flag(key)) {
        Text(title)
        Text(
          key == "context" && state.checksDialogue
            ? "Two steps. The translation appears at once, then this model checks the dialogue with its notes on the scene and corrects it on screen."
            : detail)
      }.disabled(key == "autoAdd" && !state.extras.story.contains("suggest"))
    }
    if state.effectiveAnalysis.provider == "joint" && !state.linked {
      Text("Uses the translation model and its timing.").foregroundStyle(.secondary)
    }
  }

  private func flag(_ key: String) -> Binding<Bool> {
    Binding(
      get: { state.extras.story.contains(key) },
      set: { on in
        var next = state.extras.story.filter { $0 != key }
        if on {
          next.append(key)
        } else if key == "suggest" {
          next.removeAll { $0 == "autoAdd" }
        }
        state.extras.story = next
      })
  }
}

@MainActor struct ModeOptions: View {
  @ObservedObject var state: MacState

  var body: some View {
    Section {
      DisclosureGroup("Base style") {
        BaseStyleFields(style: $state.extras.baseStyle, temporary: state.profile.isEmpty)
      }
    }.disabled(state.editingLocked)
    timing
  }

  private var timing: some View {
    Section(state.manual || state.onInput ? "Request limits" : "Frequency and timeouts") {
      Toggle(
        "Accurate OCR for small text",
        isOn: state.source == WindowOCR.fast ? $state.accurateOCR : .constant(true)
      )
      .disabled(state.active || state.source != WindowOCR.fast)
      Text("The first scan may take longer. If it stalls, turn this off and reopen Ludoglot.")
        .font(.callout).foregroundStyle(.secondary)
      DisclosureGroup("Adjust timing") {
        Grid(alignment: .leading, horizontalSpacing: 18, verticalSpacing: 8) {
          GridRow {
            Text("Task")
            Text("Interval (ms)")
            Text("Timeout (s)")
          }.foregroundStyle(.secondary)
          ForEach(state.timingRows, id: \.key) { row in
            GridRow {
              Text(row.title)
              if row.showInterval {
                field(row.key, row.title, 0)
              } else {
                Text(state.manual ? "On shortcut" : "On input").foregroundStyle(.secondary)
              }
              field(row.key, row.title, 1)
            }
          }
        }.frame(maxWidth: .infinity, alignment: .leading).disabled(state.active)
        Text(
          "The minimum interval separates requests. Unchanged text is translated only once."
        )
        .font(.callout).foregroundStyle(.secondary)
      }
    }
  }

  private func field(_ key: String, _ title: String, _ index: Int) -> some View {
    let value = Binding<Int>(
      get: { state.extras.timing[key]![index] },
      set: {
        state.extras.timing[key]![index] =
          index == 0 ? min(300000, max(0, $0)) : min(180, max(1, $0))
      })
    return TextField(
      title + (index == 0 ? " · interval (ms)" : " · timeout (s)"),
      value: value, format: .number.grouping(.never)
    )
    .labelsHidden().frame(width: 92).textFieldStyle(.roundedBorder)
  }
}

private struct BaseStyleFields: View {
  @Binding var style: BaseStyle
  let temporary: Bool
  private let scales = [125, 150, 175, 200]
  private var textSize: Binding<Int> {
    Binding(
      get: { style.size > 0 ? style.size : style.scale },
      set: { percent in
        guard percent >= 100 else { return }
        style.size = 0
        style.scale = percent
      })
  }

  private func picker(_ label: String, _ value: Binding<String?>, fallback: String) -> some View {
    let color = Binding<Color>(
      get: { Color(hex: value.wrappedValue ?? fallback) },
      set: { if let hex = $0.hex { value.wrappedValue = hex } })
    return HStack {
      ColorPicker(label, selection: color, supportsOpacity: false)
      Text(value.wrappedValue ?? "Automatic").font(.callout.monospaced())
      Button("Auto") { value.wrappedValue = nil }.disabled(value.wrappedValue == nil)
        .accessibilityLabel("Automatic " + label.lowercased())
    }
  }

  var body: some View {
    let sample = style.json.merging(["customInk": style.color != nil, "align": "center"]) { a, _ in a }
    StyleSample(style: sample).frame(height: StyleSample.height)
      .background(LinearGradient(colors: [.gray, .black], startPoint: .leading, endPoint: .trailing))
    Picker("Font", selection: $style.font) {
      Text("Sans serif").tag("sans")
      Text("Serif").tag("serif")
      Text("Monospace").tag("mono")
      Text("Easy to read").tag("legible")
    }
    Picker(selection: textSize) {
      Text("Same as the game").tag(100)
      ForEach(scales, id: \.self) { Text("\($0)%").tag($0) }
      if style.scale > 100 && !scales.contains(style.scale) {
        Text("\(style.scale)%").tag(style.scale)
      }
      if style.size > 0 { Text("Fixed · \(style.size)").tag(style.size) }
    } label: {
      Text("Text size")
      Text("Long translations may still use smaller text.")
    }
    picker("Text color", $style.color, fallback: "#ffffff")
    picker("Background", $style.background, fallback: "#0c111a")
    Slider(value: Binding(get: { Double(style.opacity) }, set: { style.opacity = Int($0) }),
      in: 0...100, step: 1) { Text("Background opacity · \(style.opacity)%") }
    if style.opacity < 80 {
      Text("The original text may show through.").foregroundStyle(.secondary)
    }
    Text("Automatic colors follow the background of the game. " + (temporary
      ? "No profile selected. Changes are temporary."
      : "Saved for this profile when translation starts."))
      .font(.callout).foregroundStyle(.secondary)
    Button("Reset to automatic") { style = BaseStyle() }.disabled(style == BaseStyle())
  }
}

struct StyleSample: NSViewRepresentable {
  static let height = 68.0
  static let line = 29.0
  let style: Message
  func makeNSView(context: Context) -> TranslationCanvas {
    let preview = TranslationCanvas()
    preview.clipsToBounds = true
    return preview
  }
  func updateNSView(_ view: TranslationCanvas, context: Context) {
    var sample = style
    // Sizes refer to a surface 800 points high.
    if let fixed = style["size"] as? Int { sample["size"] = Double(fixed) * 800 / Self.height }
    view.blocks = [
      ["text": "Sample text", "box": [0.0, 0.0, 1.0, 1.0], "line": Self.line / Self.height, "style": sample]
    ]
  }
}

private extension Color {
  init(hex: String) {
    let n = UInt32(hex.dropFirst(), radix: 16) ?? 0
    self.init(
      .sRGB, red: Double(n >> 16) / 255, green: Double((n >> 8) & 255) / 255,
      blue: Double(n & 255) / 255)
  }
  var hex: String? {
    guard let rgb = NSColor(self).usingColorSpace(.sRGB) else { return nil }
    let bytes = [rgb.redComponent, rgb.greenComponent, rgb.blueComponent].map {
      Int((max(0, min(1, $0)) * 255).rounded())
    }
    return String(format: "#%02x%02x%02x", bytes[0], bytes[1], bytes[2])
  }
}
