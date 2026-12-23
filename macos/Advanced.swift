import SwiftUI

struct Extras {
  var story = ["context"]
  var visual = [
    "auto", "areas", "types", "font", "size", "color", "align", "position", "background", "reuse",
  ]
  var display = "replace"
  static func pace(_ name: String, remote: Bool) -> [String: [Int]] {
    let fast = name == "fast"
    let eco = name == "eco"
    return [
      "ocr": [fast ? 150 : eco ? 1000 : 350, 8],
      "translation": [
        fast ? 0 : eco ? 1500 : remote ? 1000 : 0, remote ? 90 : 30,
      ],
      "analysis": [fast ? 1500 : eco ? 15000 : 4000, 60],
      "graphics": [fast ? 15000 : eco ? 90000 : 30000, 90],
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
  var json: Message { ["story": story, "visual": visual, "display": display, "timing": timing] }
  mutating func restore(_ data: Message) {
    story = data["story"] as? [String] ?? story
    visual = data["visual"] as? [String] ?? visual
    display = data["display"] as? String ?? display
    if let pairs = data["timing"] as? [String: [Int]] {
      for (key, value) in pairs where value.count == 2 { timing[key] = value }
    }
  }
}

extension MacState {
  var activePreset: String? {
    let rows = timingRows
    let matches = ["balanced", "fast", "eco"].filter { name in
      let pace = Extras.pace(name, remote: translation.remote)
      return rows.allSatisfy { row in
        let actual = extras.timing[row.key]
        let defaults = pace[row.key]
        return row.showInterval ? actual == defaults : actual?.last == defaults?.last
      }
    }
    // In manual mode two presets may have the same visible rows.
    return matches.first {
      Extras.pace($0, remote: translation.remote)["ocr"] == extras.timing["ocr"]
    }
      ?? matches.first
  }

  var timingRows: [(key: String, title: String, showInterval: Bool)] {
    var rows = [("ocr", "OCR", !manual), ("translation", "Translation", true)]
    if !["off", "joint"].contains(effectiveAnalysis.provider),
      extras.story.contains(where: { $0 != "autoAdd" })
    {
      rows.append(("analysis", "Narrative", true))
    }
    if visualEnabled { rows.append(("graphics", "Graphics", true)) }
    return rows
  }
}

@MainActor struct ModeOptions: View {
  @ObservedObject var state: MacState
  private let narrative = [
    ("characters", "Characters and relationships"), ("setting", "Setting"),
    ("context", "Update scene context"),
    ("glossary", "Analyze glossary usage"), ("suggest", "Suggest new terms"),
    ("autoAdd", "Add suggestions automatically"), ("consistency", "Consistent terminology"),
    ("tone", "Tone and register"), ("review", "Review translations"),
  ]
  private let appearance = [
    ("auto", "Analyze new layouts automatically"), ("areas", "Detect text regions"),
    ("types", "Text type"),
    ("font", "Match font family"), ("size", "Size"), ("color", "Text color"),
    ("align", "Alignment"), ("position", "Position"), ("background", "Background"),
    ("save", "Save styles to profile"), ("reuse", "Reuse styles"),
  ]
  var body: some View {
    if state.effectiveAnalysis.provider != "off" {
      Section {
        DisclosureGroup("Narrative analysis") {
          switches(narrative, $state.extras.story).disabled(state.active)
          Text(
            "Your glossary rules take priority. Scene notes are kept in memory only."
          )
          .font(.callout).foregroundStyle(.secondary)
        }
      } footer: {
        if state.effectiveAnalysis.provider == "joint" {
          Text("Uses the translation model and its timing.")
        }
      }
    }
    Section("Graphics analysis") {
      if !state.linked {
        RoleFields(
          choice: $state.graphics,
          providers: [
            "off", "local", "gemini", "claude", "openai", "compatible", "codex", "claude-code",
          ], local: state.models.filter { $0.id == "gemma4-e2b" }, busy: state.busy
        ) { state.loadModels(analysis: false, visual: true) }.disabled(state.active)
      }
      if state.visualEnabled {
        DisclosureGroup("Style options") {
          switches(appearance.filter { !state.linked || $0.0 != "auto" }, $state.extras.visual)
            .disabled(state.active)
        }
      }
    }
    if state.active && state.visualEnabled {
      Section {
        Button("Analyze screen now") { state.analyze() }
      } footer: {
        Text(
          "Return to the selected window. Analysis starts once the minimum interval has elapsed.")
      }
    }
    if !state.visualEnabled && !state.active && !state.library.isEmpty {
      Section { switches([("reuse", "Reuse saved styles")], $state.extras.visual) }
    }
    StyleEditor(state: state).id(state.profile)
    timing
  }

  private var timing: some View {
    let name = state.activePreset
    return Section("Frequency and timeouts") {
      Picker(
        selection: Binding(
          get: { name ?? "custom" },
          set: { if $0 != "custom" { state.preset($0) } }
        )
      ) {
        if name == nil { Text("Custom").tag("custom") }
        Text("Fast").tag("fast")
        Text("Balanced").tag("balanced")
        Text("Power saver").tag("eco")
      } label: {
        Text("Reading preset")
        Text("This also changes timing for inactive models.")
      }.disabled(state.active)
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
                Text("Manual").foregroundStyle(.secondary)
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
      ).disabled(
        (key == "autoAdd" && !state.extras.story.contains("suggest"))
          || (key == "save" && state.profile.isEmpty))
    }
  }
}

private let sampleHeight = 56.0
private let defaultStyleSize = 24.0
private let styleSamples = [
  "dialogue": "Open the gate.", "menu": "Settings", "name": "Avery",
  "description": "A small iron key.", "choice": "Ask for help", "check": "Success",
  "tooltip": "Hold to inspect", "other": "Chapter one",
]

private struct StyleSample: NSViewRepresentable {
  let style: Message
  func makeNSView(context: Context) -> TranslationCanvas {
    let preview = TranslationCanvas()
    preview.clipsToBounds = true
    return preview
  }
  func updateNSView(_ view: TranslationCanvas, context: Context) {
    var sample = style
    // Style sizes refer to an 800-point surface in styles.py and TranslationCanvas.
    sample["size"] = (style["size"] as? Double ?? defaultStyleSize) * 800 / sampleHeight
    let label = styleSamples[style["kind"] as? String ?? ""] ?? "Sample text"
    view.blocks = [["text": label, "box": [0.0, 0.0, 1.0, 1.0], "style": sample]]
  }
}

@MainActor private struct StyleEditor: View {
  @ObservedObject var state: MacState
  @State private var choice = ""

  var body: some View {
    if state.active {
      if !state.regions.isEmpty {
        Section("Edit styles") {
          fields(state.layout, state.regions)
        }
      }
    } else if !state.profile.isEmpty {
      if state.stylesUnavailable {
        Section { Text("Cannot read saved styles. New styles will stay in memory.") }
      } else if let first = state.library.keys.sorted().first {
        let selection = state.library[choice] == nil ? first : choice
        Section {
          DisclosureGroup(
            state.library.count == 1
              ? "Saved styles · 1 layout" : "Saved styles · \(state.library.count) layouts"
          ) {
            Picker("Layout", selection: Binding(get: { selection }, set: { choice = $0 })) {
              ForEach(Array(state.library.keys.sorted().enumerated()), id: \.element) { n, key in
                let kinds = (state.library[key] ?? []).compactMap { $0["kind"] as? String }
                let names = Set(kinds).sorted().map(\.capitalized).joined(separator: ", ")
                Text("\(n + 1) · \(names)").tag(key)
              }
            }
            if let items = state.library[selection], !items.isEmpty {
              fields(selection, items)
            }
          }
        }.disabled(state.editingLocked)
      }
    }
  }

  private func fields(_ key: String, _ items: [Message]) -> some View {
    StyleFields(items: items) { index, style in
      state.updateStyle(key, previous: items, index: index, style: style)
    }
    .id(key)
    .disabled(state.savingStyles)
  }
}

/// Whole percentages only. SwiftUI's stepped slider requires at least one full step.
func styleRange(_ box: [Double], _ index: Int) -> ClosedRange<Double>? {
  let lower = index < 2 ? 0.0 : 1.0
  let upper = floor(100 * (1 - box[(index + 2) % 4]) + 1e-8)
  return upper > lower ? lower...upper : nil
}

private struct StyleFields: View {
  let items: [Message]
  let save: (Int?, Message?) -> Void
  @State private var selection = 0
  private var index: Int { items.indices.contains(selection) ? selection : 0 }
  @State private var draft: Message = [:]
  @State private var remove = false
  @State private var reset = false

  private func option(_ key: String) -> Binding<String> {
    Binding(get: { draft[key] as? String ?? "" }, set: { draft[key] = $0 })
  }

  var body: some View {
    Picker("Region", selection: Binding(get: { index }, set: { selection = $0 })) {
      ForEach(items.indices, id: \.self) { i in
        let kind = (items[i]["kind"] as? String ?? "other").capitalized
        Text("\(i + 1) · \(kind)").tag(i)
      }
    }
    .onChange(of: index, initial: true) { _, i in draft = items[i] }
    .onChange(of: NSArray(array: items)) { _, _ in
      selection = index
      draft = items[index]
      remove = false
      reset = false
    }
    if !draft.isEmpty {
      StyleSample(style: draft).frame(height: sampleHeight)
      Picker("Text type", selection: option("kind")) {
        ForEach(styleSamples.keys.sorted(), id: \.self) { key in
          Text(key.capitalized).tag(key)
        }
      }
      Picker("Font", selection: option("font")) {
        Text("Sans serif").tag("sans")
        Text("Serif").tag("serif")
        Text("Monospace").tag("mono")
      }
      Picker("Alignment", selection: option("align")) {
        Text("Left").tag("left")
        Text("Center").tag("center")
        Text("Right").tag("right")
      }.pickerStyle(.segmented)
      let size = Binding<Double>(
        get: { draft["size"] as? Double ?? defaultStyleSize }, set: { draft["size"] = $0 })
      Slider(value: size, in: 8...160, step: 1) { Text("Size · \(Int(size.wrappedValue))") }
      TextField("Text · #RRGGBB", text: option("color"))
      TextField("Background · #RRGGBB", text: option("background"))
      if let box = draft["box"] as? [Double], box.count == 4 {
        DisclosureGroup("Region bounds") {
          ForEach(0..<4, id: \.self) { n in
            let label = ["Left", "Top", "Width", "Height"][n]
            let value = (box[n] * 100).rounded()
            let text = "\(label) · \(Int(value))%"
            if let range = styleRange(box, n) {
              let coord = Binding<Double>(
                get: { min(range.upperBound, max(range.lowerBound, value)) },
                set: { v in
                  var next = box
                  next[n] = min(1 - box[(n + 2) % 4], v / 100)
                  draft["box"] = next
                })
              Slider(value: coord, in: range, step: 1) { Text(text) }
            } else {
              Text(text).foregroundStyle(.secondary)
            }
          }
        }
      }
      HStack {
        Button("Apply changes") { save(index, draft) }
        Button("Remove style", role: .destructive) { remove = true }
          .confirmationDialog("Remove this style?", isPresented: $remove) {
            Button("Remove style", role: .destructive) { save(index, nil) }
            Button("Cancel", role: .cancel) {}
          }
        if items.count > 1 {
          Button("Reset layout", role: .destructive) { reset = true }
            .confirmationDialog("Remove every style in this layout?", isPresented: $reset) {
              Button("Reset layout", role: .destructive) { save(nil, nil) }
              Button("Cancel", role: .cancel) {}
            }
        }
      }
    }
  }
}
