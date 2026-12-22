import SwiftUI

enum TextPages {
  static func split(_ text: String) -> [String] {
    var remaining = text[...]
    var pages: [String] = []
    while !remaining.isEmpty {
      let head = remaining.prefix(340)
      let end =
        head.endIndex == remaining.endIndex
        ? head.endIndex
        : (head.lastIndex(where: { $0.isWhitespace && $0 != "\n" }) ?? head.endIndex)
      let cut = end == remaining.startIndex ? head.endIndex : end
      pages.append(String(remaining[..<cut]).trimmingCharacters(in: .whitespacesAndNewlines))
      remaining = remaining[cut...].drop(while: { $0.isWhitespace })
    }
    return pages.isEmpty ? [""] : pages
  }
}

struct Extras {
  var story = ["context"]
  var visual = ["areas", "types", "size", "color", "align", "position", "background", "reuse"]
  var display = "classic"
  var timing = [
    "ocr": [250, 4], "translation": [0, 25], "analysis": [3000, 60], "graphics": [30000, 90],
  ]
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

@MainActor struct AdvancedPane: View {
  @ObservedObject var state: MacState
  let graphics: Bool
  private let narrative = [
    ("characters", "Personaggi e relazioni"), ("setting", "Ambientazione"),
    ("context", "Aggiorna il contesto"),
    ("glossary", "Analizza il glossario"), ("suggest", "Suggerisci nuovi termini"),
    ("autoAdd", "Aggiungi automaticamente i suggerimenti"), ("consistency", "Coerenza dei termini"),
    ("tone", "Tono e registro"), ("review", "Revisione linguistica"),
  ]
  private let appearance = [
    ("auto", "Analizza automaticamente i nuovi layout"), ("areas", "Riconosci le aree"),
    ("types", "Tipo di testo"),
    ("font", "Famiglia di caratteri simile"), ("size", "Dimensione"), ("color", "Colore del testo"),
    ("align", "Allineamento"), ("position", "Posizione"), ("background", "Sfondo"),
    ("save", "Salva gli stili nel profilo"), ("reuse", "Riusa gli stili"),
  ]
  var body: some View {
    Form {
      if graphics {
        Section("Visualizzazione") {
          Picker("Modalità", selection: $state.extras.display) {
            Text("Sottotitoli").tag("classic")
            Text("Overlay adattivo").tag("adaptive")
            Text("Sostituzione visiva").tag("replace")
          }
          Text(
            "Se la posizione è incerta, restano i sottotitoli. L’analisi usa la sola area selezionata."
          ).font(.callout).foregroundStyle(.secondary)
        }.disabled(state.active)
        Section("Modello visivo") {
          RoleFields(
            choice: $state.graphics,
            providers: [
              "off", "local", "gemini", "claude", "openai", "compatible", "codex", "claude-code",
            ], local: state.models.filter { $0.id == "gemma4-e2b" }, busy: state.busy
          ) { state.loadModels(analysis: false, visual: true) }
        }.disabled(state.active || state.extras.display == "classic")
        Section("Stili") { switches(appearance, $state.extras.visual) }
          .disabled(state.active || state.extras.display == "classic")
        if state.active && state.visualEnabled {
          Button("Analizza schermata adesso") { state.analyze() }
          Text(
            "Torna alla finestra scelta. L’analisi parte quando è in primo piano e l’intervallo minimo è trascorso."
          )
        }
        if !state.regions.isEmpty {
          StyleEditor(state: state)
        }
      } else {
        Section("Analisi narrativa") {
          Text(
            state.analysis.provider == "off"
              ? "Scegli un servizio di analisi in Modelli."
              : "Le regole del tuo glossario hanno la precedenza. Le note narrative restano in memoria."
          )
          switches(narrative, $state.extras.story)
        }.disabled(state.analysis.provider == "off" || state.active)
        Section("Frequenza e attesa massima") {
          ForEach(["ocr", "translation", "analysis", "graphics"], id: \.self) { key in
            let titles = [
              "ocr": "OCR", "translation": "Traduzione", "analysis": "Narrativa",
              "graphics": "Grafica",
            ]
            let inactive =
              (key == "analysis" && ["off", "joint"].contains(state.analysis.provider))
              || (key == "graphics" && !state.visualEnabled)
            HStack {
              Text(titles[key] ?? key)
              Spacer()
              ForEach(0..<2, id: \.self) { i in
                let value = Binding<Int>(
                  get: { state.extras.timing[key]![i] },
                  set: {
                    state.extras.timing[key]![i] = min(
                      i == 0 ? 300000 : 180, max(i == 0 ? 0 : 1, $0))
                  })
                TextField("", value: value, format: .number.grouping(.never)).labelsHidden().frame(
                  width: 68
                ).textFieldStyle(.roundedBorder)
                Text(i == 0 ? "ms min." : "s max.").foregroundStyle(.secondary)
              }
            }.disabled(inactive)
          }
          Text(
            "Intervallo minimo tra richieste e tempo massimo per una risposta. Lo stesso testo non genera richieste periodiche."
          ).font(.callout)
        }.disabled(state.active)
      }
    }.formStyle(.grouped)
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

@MainActor struct StyleEditor: View {
  @ObservedObject var state: MacState
  @State var index = 0
  @State var draft: Message = [:]
  private func option(_ key: String) -> Binding<String> {
    Binding(get: { draft[key] as? String ?? "" }, set: { draft[key] = $0 })
  }
  var body: some View {
    Section("Correggi stili") {
      Picker("Regione", selection: $index) {
        ForEach(state.regions.indices, id: \.self) { i in
          Text("\(i+1) · \(state.regions[i]["kind"] as? String ?? "")").tag(i)
        }
      }
      if !draft.isEmpty {
        Picker("Carattere", selection: option("font")) {
          Text("Lineare").tag("sans")
          Text("Con grazie").tag("serif")
          Text("Monospazio").tag("mono")
        }
        Picker("Allineamento", selection: option("align")) {
          Text("Sinistra").tag("left")
          Text("Centro").tag("center")
          Text("Destra").tag("right")
        }.pickerStyle(.segmented)
        let size = Binding<Double>(
          get: { draft["size"] as? Double ?? 24 }, set: { draft["size"] = $0 })
        Slider(value: size, in: 8...160, step: 1) { Text("Dimensione · \(Int(size.wrappedValue))") }
        TextField("Testo · #RRGGBB", text: option("color"))
        TextField("Sfondo · #RRGGBB", text: option("background"))
        DisclosureGroup("Area della regione") {
          ForEach(0..<4, id: \.self) { n in
            let coord = Binding<Double>(
              get: { (draft["box"] as? [Double])?[n] ?? 0 },
              set: { v in
                if var box = draft["box"] as? [Double], box.count == 4 {
                  box[n] = v
                  draft["box"] = box
                }
              })
            Slider(value: coord, in: 0...1, step: 0.01) {
              Text(
                ["X", "Y", "Larghezza", "Altezza"][n] + " · "
                  + String(Int(coord.wrappedValue * 100)) + "%")
            }
          }
        }
        HStack {
          Button("Applica correzione") {
            guard state.regions.indices.contains(index) else { return }
            var items = state.regions
            items[index] = draft
            state.correct(items)
          }
          Button("Ripristina layout") { state.correct([]) }
        }
      }
    }.onChange(of: index, initial: true) { _, _ in read() }
      .onChange(of: state.layout) { _, _ in
        index = 0
        read()
      }
      .onChange(of: signature) { _, _ in read() }
  }
  private var signature: Data? {
    guard state.regions.indices.contains(index) else { return nil }
    return try? JSONSerialization.data(withJSONObject: state.regions[index], options: .sortedKeys)
  }
  private func read() {
    if state.regions.indices.contains(index) { draft = state.regions[index] } else { index = 0 }
  }
}
