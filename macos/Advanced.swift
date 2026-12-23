import SwiftUI

struct BaseStyle: Equatable {
  var color: String?
  var background: String?
  var opacity = 100
  var font = "sans"
  /// Zero follows the size of the original text.
  var size = 0

  init(_ data: Message = [:]) {
    color = data["color"] as? String
    background = data["background"] as? String
    opacity = max(0, min(100, data["opacity"] as? Int ?? 100))
    font = data["font"] as? String ?? "sans"
    size = data["size"] as? Int ?? 0
  }

  var json: Message {
    var values: Message = [:]
    if let color { values["color"] = color }
    if let background { values["background"] = background }
    if opacity < 100 { values["opacity"] = opacity }
    if font != "sans" { values["font"] = font }
    if size > 0 { values["size"] = size }
    return values
  }
}

struct Extras {
  var baseStyle = BaseStyle()
  var story = ["characters", "setting", "context"]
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

/// What the context model keeps track of.
@MainActor struct ContextOptions: View {
  @ObservedObject var state: MacState
  private let narrative = [
    ("characters", "Character names and aliases"), ("setting", "Places and setting"),
    ("context", "Current scene"),
  ]
  private let terminology = [
    ("glossary", "Analyze glossary usage"), ("suggest", "Suggest new terms"),
    ("autoAdd", "Add suggestions automatically"), ("consistency", "Consistent terminology"),
    ("tone", "Tone and register"), ("review", "Check numbers and negations"),
  ]

  var body: some View {
    DisclosureGroup("What to keep track of") {
      switches(narrative, $state.extras.story)
      Text("Scene notes last only for this session.")
        .font(.callout).foregroundStyle(.secondary)
      DisclosureGroup("Glossary and translation checks") {
        switches(terminology, $state.extras.story)
        Text("Your glossary rules always take priority.")
          .font(.callout).foregroundStyle(.secondary)
      }
    }
    if state.effectiveAnalysis.provider == "joint" && !state.linked {
      Text("Uses the translation model and its timing.").foregroundStyle(.secondary)
    }
  }

  private func switches(_ labels: [(String, String)], _ flags: Binding<[String]>) -> some View {
    ForEach(labels, id: \.0) { key, label in
      Toggle(
        label,
        isOn: Binding(
          get: { flags.wrappedValue.contains(key) },
          set: { on in
            var next = flags.wrappedValue.filter { $0 != key }
            if on {
              next.append(key)
            } else if key == "suggest" {
              next.removeAll { $0 == "autoAdd" }
            }
            flags.wrappedValue = next
          })
      ).disabled(key == "autoAdd" && !state.extras.story.contains("suggest"))
    }
  }
}

@MainActor struct ModeOptions: View {
  @ObservedObject var state: MacState

  var body: some View {
    DeepAnalysisModel(state: state)
    Section {
      DisclosureGroup("Base style") {
        BaseStyleFields(style: $state.extras.baseStyle, temporary: state.profile.isEmpty)
      }
    }.disabled(state.editingLocked)
    timing
  }

  private var timing: some View {
    Section(state.manual || state.onInput ? "Request limits" : "Frequency and timeouts") {
      Toggle("Accurate OCR for small text", isOn: $state.accurateOCR)
        .disabled(state.active)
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

/// Both switches of the learned screens, in Modes and in Screens.
@MainActor struct ScreenSwitches: View {
  @ObservedObject var state: MacState

  var body: some View {
    Toggle(isOn: $state.useScreens) {
      Text("Use learned screens")
      Text(
        "Recognizes the pages saved for this game and keeps dialogue, choices and menus apart. Turn it off if texts end up joined or in the wrong place: each page is then read on its own.")
    }
    Toggle(isOn: $state.deep) {
      Text("Deep analysis · Learn new screens")
      Text(
        "A model looks at a picture of each new page, once, and saves where its parts are."
          + (state.manual || state.onInput
            ? "" : " In automatic modes, press Learn this screen in the bar below."))
    }
    .disabled(!state.useScreens)
  }
}

/// The model that learns how each screen is organized.
@MainActor private struct DeepAnalysisModel: View {
  @ObservedObject var state: MacState

  var body: some View {
    Section {
      ScreenSwitches(state: state)
      if state.deepActive && state.linked {
        Text("Uses the translation model.").foregroundStyle(.secondary)
      } else if state.deepActive {
        RoleFields(
          choice: $state.reader,
          providers: [
            "off", "local", "gemini", "claude", "openai", "compatible", "codex", "claude-code",
          ], local: state.models.filter { $0.id == "gemma4-e2b" }, busy: state.busy
        ) { state.loadModels(.layout) }
      }
    } header: {
      purpose(
        "Screens and Deep analysis",
        "Optional. Changes how text is grouped, where it goes and its colors, never the words. "
          + (state.layoutCount == 1
            ? "1 screen learned." : "\(state.layoutCount) screens learned."))
    }.disabled(state.active)
  }
}

private struct BaseStyleFields: View {
  @Binding var style: BaseStyle
  let temporary: Bool
  private var sizes: [Int] {
    Array(Set([14, 16, 18, 20, 22, 24, 28, 32, 36, 40, 48] + (style.size > 0 ? [style.size] : [])))
      .sorted()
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
    StyleSample(style: sample).frame(height: sampleHeight)
      .background(LinearGradient(colors: [.gray, .black], startPoint: .leading, endPoint: .trailing))
    Picker("Font", selection: $style.font) {
      Text("Sans serif").tag("sans")
      Text("Serif").tag("serif")
      Text("Monospace").tag("mono")
    }
    Picker(selection: $style.size) {
      Text("Same as the game").tag(0)
      ForEach(sizes, id: \.self) { Text("\($0)").tag($0) }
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

private let sampleHeight = 56.0

private struct StyleSample: NSViewRepresentable {
  let style: Message
  func makeNSView(context: Context) -> TranslationCanvas {
    let preview = TranslationCanvas()
    preview.clipsToBounds = true
    return preview
  }
  func updateNSView(_ view: TranslationCanvas, context: Context) {
    var sample = style
    // Sizes refer to a surface 800 points high.
    sample["size"] = Double(style["size"] as? Int ?? 24) * 800 / sampleHeight
    view.blocks = [["text": "Sample text", "box": [0.0, 0.0, 1.0, 1.0], "style": sample]]
  }
}
