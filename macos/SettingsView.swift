import SwiftUI

private let startDelay = 5
private let providerNames = [
    "joint":"Unisci alla traduzione","codex":"Codex CLI","claude-code":"Claude Code CLI",
    "local": "Su questo Mac",
    "gemini": "Google Gemini",
    "claude": "Anthropic Claude",
    "openai": "OpenAI",
    "compatible": "Compatibile OpenAI",
    "off": "Disattivata",
]

@MainActor
struct SettingsView: View {
    @ObservedObject var state: MacState
    @State private var pane = Pane.game

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                List(Pane.allCases, selection: $pane) { pane in
                    Label(pane.title, systemImage: pane.symbol)
                }
                .listStyle(.sidebar)
                .frame(width: 170)
                Divider()
                content
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            Divider()
            SessionBar(state: state)
        }
        .frame(minWidth: 760, idealWidth: 840, minHeight: 590, idealHeight: 660)
        .onChange(of: state.active) { _, active in
            if !active { state.offline = false }
        }
    }

    @ViewBuilder private var content: some View {
        switch pane {
        case .game: GamePane(state: state)
        case .models: ModelsPane(state: state)
        case .story: AdvancedPane(state:state,graphics:false)
        case .graphics: AdvancedPane(state:state,graphics:true)
        case .glossary: GlossaryPane(state: state)
        }
    }
}

private enum Pane: CaseIterable, Identifiable {
    case game, models, story, graphics, glossary

    var id: Self { self }

    var title: String {
        switch self {
        case .game: "Finestra"
        case .models: "Modelli"
        case .story:"Analisi e tempi"
        case .graphics:"Grafica"
        case .glossary: "Glossario"
        }
    }

    var symbol: String {
        switch self {
        case .game: "gamecontroller"
        case .models: "cpu"
        case .story:"slider.horizontal.3"
        case .graphics:"text.viewfinder"
        case .glossary: "character.book.closed"
        }
    }
}

// MARK: - Sessione

/// Always visible, so the confirmations sit next to the button they unlock.
@MainActor
private struct SessionBar: View {
    @ObservedObject var state: MacState

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if state.active {
                Text("Per cambiare le impostazioni, ferma la traduzione.")
                    .font(.callout)
                    .foregroundStyle(.secondary)
            } else {
                Toggle("Autorizzo la lettura della finestra scelta. Per i giochi, confermo la partita offline.", isOn: $state.offline)
                    .disabled(state.selected == 0)
                if state.needsConsent { consent }
                if state.needsImages {
                  Toggle("Autorizzo per questa sessione l’invio di immagini dell’area selezionata a "+destination(state.graphics)+". Possono esserci costi.",isOn:$state.imageConsent)
                }
            }
            HStack(spacing: 12) {
                Image(systemName: symbol)
                    .font(.title2)
                    .foregroundStyle(state.active ? Color.green : Color.secondary)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 2) {
                    Text(title).font(.headline)
                    if !state.status.isEmpty {
                        Text(state.status)
                            .font(.callout)
                            .foregroundStyle(.secondary)
                            .lineLimit(2)
                            .help(state.status)
                    }
                }
                .accessibilityElement(children: .combine)
                Spacer(minLength: 12)
                if !state.shortcut.isEmpty {
                    Text("Scorciatoia \(state.shortcut)")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                        .fixedSize()
                }
                action
            }
        }
        .toggleStyle(.checkbox)
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.bar)
    }

    private var consent: some View {
        Toggle(isOn: $state.consent) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Autorizzo l’invio del testo per questa sessione")
                Group {
                    Text(verbatim: "Traduzione: \(destination(state.translation))")
                    Text(verbatim: "Analisi: \(destination(state.analysis))")
                }
                .lineLimit(2)
                .truncationMode(.middle)
                Text("I servizi esterni ricevono dialoghi, glossario e contesto. Le API possono avere costi.")
                    .foregroundStyle(.secondary)
            }
            .font(.callout)
        }
    }

    private var action: some View {
        Button {
            if state.active { state.stop() } else { state.start() }
        } label: {
            Label(
                state.active ? "Ferma" : "Avvia",
                systemImage: state.active ? "stop.fill" : "play.fill"
            )
            .frame(minWidth: 90)
        }
        .buttonStyle(.borderedProminent)
        .controlSize(.large)
        .tint(state.active ? .red : .accentColor)
        .keyboardShortcut(.return, modifiers: .command)
        .disabled(!state.active && !state.canStart)
    }

    private var title: String {
        if state.active { return "Traduzione attiva" }
        return state.busy ? "Download in corso" : "Traduzione ferma"
    }

    private var symbol: String {
        if state.active { return "captions.bubble.fill" }
        return state.busy ? "arrow.down.circle" : "captions.bubble"
    }

    private func destination(_ choice: MacChoice) -> String {
        guard choice.provider == "compatible" else {
            return providerNames[choice.provider] ?? choice.provider
        }
        return choice.base.isEmpty ? "indirizzo API da inserire" : choice.base
    }
}

// MARK: - Gioco

@MainActor
private struct GamePane: View {
    @ObservedObject var state: MacState

    var body: some View {
        Form {
            Group {
                if !state.permission { permission }
                Section("Finestra") {
                    Picker("Finestra o gioco", selection: $state.selected) {
                        Text("Scegli una finestra").tag(UInt32(0))
                        ForEach(state.windows) { Text($0.label).tag($0.id) }
                    }
                    LabeledContent("Finestra assente?") {
                        Button("Aggiorna elenco", systemImage: "arrow.clockwise") { state.refresh() }
                    }
                }
                Section("Profilo del glossario") {
                    Picker("Profilo",selection:$state.mode) {
                        Text("Senza profilo").tag("none")
                        if let game = state.game, !game.automatic.isEmpty { Text("Automatico · " + game.owner).tag("auto") }
                        Text("Scegli per nome").tag("manual")
                    }
                    if state.mode == "manual" {
                        if !state.savedProfiles.isEmpty {
                            Menu("Profili salvati") {
                                ForEach(state.savedProfiles, id: \.self) { name in
                                    Button(name) { state.profileName = name }
                                }
                            }
                        }
                        TextField("Nome profilo",text:$state.profileName,prompt:Text("Riusa lo stesso nome per ritrovarlo"))
                    }
                    if state.profile.isEmpty { Text("Traduci anche una pagina senza salvare i testi.").foregroundStyle(.secondary) }
                }
                Section("Lingue") {
                    Picker("Lingua di partenza", selection: .constant("en")) { Text("Inglese").tag("en") }
                    Picker("Traduci in", selection: $state.target) {
                        ForEach(languages, id: \.key) { Text($0.value).tag($0.key) }
                    }
                }
                subtitles
            }
            .disabled(state.active)
        }
        .formStyle(.grouped)
    }

    private var permission: some View {
        Section {
            LabeledContent {
                Button("Richiedi permesso") { state.requestPermission() }
            } label: {
                Label("Serve il permesso di registrazione", systemImage: "lock.shield")
                Text("macOS lo richiede per leggere i sottotitoli. Viene letta solo la finestra scelta.")
            }
        }
    }

    private var subtitles: some View {
        Section("Sottotitoli") {
            Picker("Area da leggere", selection: $state.band) {
                Text("In alto").tag("top")
                Text("Al centro").tag("middle")
                Text("In basso").tag("bottom")
                Text("Intera finestra").tag("whole")
            }
            .pickerStyle(.segmented)
            Picker(selection: $state.position) {
                Text("In alto").tag("top")
                Text("In basso").tag("bottom")
            } label: {
                Text("Mostra traduzione")
                if state.band == state.position {
                    Text("Può coprire i sottotitoli originali.")
                }
            }
            .pickerStyle(.segmented)
            Toggle(isOn: delayed) {
                Text("Attendi \(startDelay) secondi")
                Text("Il tempo per tornare al gioco dopo l’avvio.")
            }
        }
    }

    private var languages: [(key: String, value: String)] {
        state.languages.sorted { $0.value < $1.value }
    }

    private var delayed: Binding<Bool> {
        Binding(
            get: { state.delay == startDelay },
            set: { state.delay = $0 ? startDelay : 0 }
        )
    }
}

// MARK: - Modelli

@MainActor
private struct ModelsPane: View {
    @ObservedObject var state: MacState

    var body: some View {
        Form {
            Group {
                Section("Traduzione") {
                    RoleFields(
                        choice: $state.translation,
                        providers: ["local", "gemini", "claude", "openai", "compatible","codex","claude-code"],
                        local: state.models.filter{$0.id != "gemma-vision"},
                        busy: state.busy
                    ) { state.loadModels(analysis: false) }
                }
                Section {
                    RoleFields(
                        choice: $state.analysis,
                        providers: ["off", "local", "gemini", "claude", "openai", "compatible","codex","claude-code"] + (state.canJoin ? ["joint"]:[]),
                        local: state.models.filter { $0.id != "hy-mt3" && $0.id != "gemma-vision" },
                        busy: state.busy
                    ) { state.loadModels(analysis: true) }
                } header: {
                    Text("Analisi del contesto")
                } footer: {
                    Text(analysisNote)
                        .foregroundStyle(.secondary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                installation
            }
            .disabled(state.active)
        }
        .formStyle(.grouped)
    }

    private var analysisNote: String {
        if state.translation.provider == "local", state.analysis.provider == "local" {
            return "Modelli locali diversi richiedono più memoria."
        }
        return "Facoltativa. Riassume la scena per aiutare le traduzioni successive."
    }

    @ViewBuilder private var installation: some View {
        if state.busy {
            Section("Installazione su questo Mac") {
                ProgressView(value: state.progress) {
                    Text("Download in corso")
                } currentValueLabel: {
                    Text(state.progress, format: .percent.precision(.fractionLength(0)))
                }
                LabeledContent("I file incompleti non vengono usati.") {
                    Button("Annulla download", role: .cancel) { state.cancelInstall() }
                }
            }
        } else { ForEach(state.models.filter { state.required.contains($0.id) }) { model in
            Section("Installazione su questo Mac") {
                LabeledContent {
                    Button(model.installed ? "Verifica e ripara" : "Scarica e installa") {
                        state.install(model.id)
                    }
                } label: {
                    Label(
                        model.name,
                        systemImage: model.installed ? "checkmark.circle.fill" : "arrow.down.circle"
                    )
                    Text("\(model.installed ? "Installato" : "Da scaricare") · \(size(model))")
                }
            }
        }
    }

    }
    private func size(_ model: MacModel) -> String {
        Int64(model.size).formatted(.byteCount(style: .file).locale(Locale(identifier: "it")))
    }
}

@MainActor
struct RoleFields: View {
    @Binding var choice: MacChoice
    let providers: [String]
    let local: [MacModel]
    let busy: Bool
    let load: () -> Void

    var body: some View {
        Picker("Servizio", selection: $choice.provider) {
            ForEach(providers, id: \.self) { Text(providerNames[$0] ?? $0).tag($0) }
        }
        switch choice.provider {
        case "off","joint":
            EmptyView()
        case "codex","claude-code":
            Text("Richiede la CLI installata e l’accesso. Può usare la rete e la quota del tuo account.").font(.callout)
            ModelPicker(selection:$choice.model,options:choice.models.map{($0,$0)})
            TextField("ID modello",text:$choice.model)
            Picker("Ragionamento",selection:$choice.effort){
              Text("Predefinito").tag("")
              ForEach(["low","medium","high","xhigh"],id:\.self){Text($0).tag($0)}
            }
        case "local":
            ModelPicker(
                selection: $choice.model,
                options: local.map { ($0.id, $0.installed ? "\($0.name) · installato" : $0.name) }
            )
            .disabled(busy)
        default:
            remote
        }
    }

    @ViewBuilder private var remote: some View {
        if custom {
            TextField(text: $choice.base, prompt: Text(verbatim: "http://192.168.1.20:11434/v1")) {
                Text("Indirizzo API")
                Text("HTTP solo in rete locale e senza token.")
            }
        }
        SecureField(text: $choice.token, prompt: Text(custom ? "Facoltativo" : "Obbligatoria")) {
            Text(custom ? "Token" : "Chiave API")
            Text("Resta solo in memoria. Svuota il campo per rimuoverla.")
        }
        LabeledContent {
            Button("Carica modelli", action: load)
                .disabled(custom ? choice.base.isEmpty : choice.token.isEmpty)
        } label: {
            Text("Elenco modelli")
            Text("Contatta il servizio senza inviare dialoghi.")
        }
        if !choice.models.isEmpty {
            ModelPicker(selection: $choice.model, options: choice.models.map { ($0, $0) })
        }
        TextField("ID modello", text: $choice.model, prompt: Text("Scegli dall’elenco o scrivi l’ID"))
    }

    private var custom: Bool { choice.provider == "compatible" }
}

@MainActor
private struct ModelPicker: View {
    @Binding var selection: String
    let options: [(id: String, label: String)]

    var body: some View {
        Picker("Modello", selection: $selection) {
            // A picker needs a tag for every value, including an empty or hand-written ID.
            if !options.contains(where: { $0.id == selection }) {
                Text(selection.isEmpty ? "Scegli un modello" : selection).tag(selection)
            }
            ForEach(options, id: \.id) { Text($0.label).tag($0.id) }
        }
    }
}

// MARK: - Glossario

@MainActor
private struct GlossaryPane: View {
    @ObservedObject var state: MacState
    @FocusState private var focused: UUID?

    var body: some View {
        if state.selected == 0 || state.profile.isEmpty {
            ContentUnavailableView(
                "Nessun profilo selezionato",
                systemImage: "gamecontroller",
                description: Text("Scegli un profilo nella scheda Finestra per usare il glossario.")
            )
        } else {
            ScrollViewReader { scroll in
                VStack(spacing: 0) {
                    header(scroll)
                    if !state.active && !state.suggestions.isEmpty {
                      Menu("Aggiungi dai suggerimenti") {
                        ForEach(state.suggestions.keys.sorted(),id:\.self){k in
                          Button(k+" → "+(state.suggestions[k] ?? "")){
                            if !state.terms.contains(where:{$0.source.lowercased()==k.lowercased()}){
                              state.terms.append(Term(source:k,target:state.suggestions[k] ?? ""))
                            }
                            state.suggestions.removeValue(forKey:k)
                          }
                        }
                      }.padding(.horizontal)
                    }
                    Divider()
                    if state.terms.isEmpty { empty } else { rows }
                }
            }
        }
    }

    private func header(_ scroll: ScrollViewProxy) -> some View {
        HStack(spacing: 8) {
            VStack(alignment: .leading, spacing: 2) {
                Text(scope).font(.headline).lineLimit(1).help(scope)
                Text("Salva prima di avviare o cambiare gioco e lingua.")
                    .font(.callout)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 12)
            Button("Aggiungi", systemImage: "plus") { add(scroll) }
                .keyboardShortcut("n", modifiers: [.command, .shift])
            Button("Salva") { state.saveTerms() }
                .keyboardShortcut("s", modifiers: .command)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 12)
        .disabled(state.active)
    }

    private var empty: some View {
        ContentUnavailableView(
            "Nessun termine",
            systemImage: "character.book.closed",
            description: Text("Aggiungi nomi da lasciare in inglese o da tradurre sempre allo stesso modo.")
        )
    }

    private var rows: some View {
        Form {
            ForEach(state.terms) { term in
                TermRow(term: binding(term), focused: $focused) {
                    state.terms.removeAll { $0.id == term.id }
                }
                .id(term.id)
                .disabled(state.active)
            }
        }
        .formStyle(.grouped)
    }

    private var scope: String {
        let game = state.mode == "manual" ? state.profileName : state.game?.label ?? ""
        return "\(game) · \(state.languages[state.target] ?? state.target)"
    }

    private func add(_ scroll: ScrollViewProxy) {
        let term = Term(source: "", target: "")
        state.terms.append(term)
        // The row can take focus only after SwiftUI has inserted it.
        Task {
            scroll.scrollTo(term.id)
            focused = term.id
        }
    }

    /// Looks terms up by ID: an index binding can outlive its row and crash while a field is focused.
    private func binding(_ term: Term) -> Binding<Term> {
        Binding(
            get: { state.terms.first { $0.id == term.id } ?? term },
            set: { value in
                guard let index = state.terms.firstIndex(where: { $0.id == term.id }) else { return }
                state.terms[index] = value
            }
        )
    }
}

@MainActor
private struct TermRow: View {
    @Binding var term: Term
    /// Kept apart from the text, which can match the original for a moment while typing.
    @State private var keep: Bool
    let focused: FocusState<UUID?>.Binding
    let remove: () -> Void

    init(term: Binding<Term>, focused: FocusState<UUID?>.Binding, remove: @escaping () -> Void) {
        _term = term
        _keep = State(initialValue: term.wrappedValue.source == term.wrappedValue.target)
        self.focused = focused
        self.remove = remove
    }

    var body: some View {
        HStack(spacing: 10) {
            TextField("Testo inglese", text: $term.source, prompt: Text("Testo inglese"))
                .labelsHidden()
                .focused(focused, equals: term.id)
            Toggle("Conserva originale", isOn: $keep)
                .toggleStyle(.checkbox)
                .fixedSize()
            TextField("Traduzione fissa", text: $term.target, prompt: Text("Traduzione fissa"))
                .labelsHidden()
                .disabled(keep)
            Button("Elimina termine", systemImage: "trash", role: .destructive, action: remove)
                .labelStyle(.iconOnly)
                .buttonStyle(.borderless)
                .help("Elimina termine")
        }
        .textFieldStyle(.roundedBorder)
        .onChange(of: term.source) { _, source in
            if keep { term.target = source }
        }
        .onChange(of: keep) { _, keep in
            term.target = keep ? term.source : ""
        }
    }
}
