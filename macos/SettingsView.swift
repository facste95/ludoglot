import SwiftUI

private let startDelay = 5
private let consentNote = " · Until you quit or change these settings. Charges may apply."

@MainActor
struct SettingsView: View {
  @ObservedObject var state: MacState
  @State var pane = Pane.game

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
  }

  @ViewBuilder private var content: some View {
    switch pane {
    case .game: GamePane(state: state)
    case .modes: ModesPane(state: state)
    case .screens: ScreensPane(state: state)
    case .shortcuts: ShortcutsPane(state: state)
    case .glossary: GlossaryPane(state: state)
    }
  }
}

enum Pane: CaseIterable, Identifiable {
  case game, modes, screens, shortcuts, glossary

  var id: Self { self }

  var title: String {
    switch self {
    case .game: "Window"
    case .modes: "Modes"
    case .screens: "Screens"
    case .shortcuts: "Shortcuts"
    case .glossary: "Glossary"
    }
  }

  var symbol: String {
    switch self {
    case .game: "gamecontroller"
    case .modes: "slider.horizontal.3"
    case .screens: "rectangle.3.group"
    case .shortcuts: "keyboard"
    case .glossary: "character.book.closed"
    }
  }
}

// MARK: - Session

/// Always visible, so the confirmations sit next to the button they unlock.
@MainActor
private struct SessionBar: View {
  @ObservedObject var state: MacState

  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      if state.active {
        if state.lastOutcome.isEmpty {
          Text("Stop translation to change settings.")
            .font(.callout)
            .foregroundStyle(.secondary)
        } else {
          Label(state.lastOutcome, systemImage: "text.viewfinder")
            .font(.callout.weight(.medium))
            .accessibilityLabel("Last scan. " + state.lastOutcome)
        }
        if !state.googleUsage.isEmpty {
          Text(state.googleUsage).font(.callout).monospacedDigit()
        }
        if state.deepActive || !state.layoutScreen.isEmpty { layout }
      } else {
        Toggle(
          "Allow reading · \(state.band == "whole" ? "Entire window" : "Selected area") · Offline game",
          isOn: $state.offline
        )
        .disabled(state.selected == 0)
        if state.needsConsent { consent }
        if state.needsImages {
          Toggle(
            "Send pictures and text of new screens to " + destination(state.effectiveReader)
              + consentNote, isOn: $state.imageConsent)
        }
      }
      HStack(spacing: 12) {
        Image(systemName: symbol)
          .font(.title2)
          .foregroundStyle(state.active ? Color.green : Color.secondary)
          .accessibilityHidden(true)
        VStack(alignment: .leading, spacing: 2) {
          Text(title).font(.headline)
          let message =
            (!state.active && !state.busy && state.game != nil ? state.configurationIssue : nil)
            ?? state.status
          if !message.isEmpty {
            Text(message)
              .font(.callout)
              .foregroundStyle(.secondary)
              .lineLimit(2)
              .help(message)
          }
        }
        .accessibilityElement(children: .combine)
        Spacer(minLength: 12)
        if !state.active && state.sessionShortcut {
          Text("Shortcut \(state.label(.session))")
            .font(.callout)
            .foregroundStyle(.secondary)
            .fixedSize()
        }
        if state.active {
          Button {
            state.toggleOverlay()
          } label: {
            Label(
              state.suspended ? "Turn reading on" : "Turn reading off",
              systemImage: state.suspended ? "eye" : "eye.slash")
          }
          .controlSize(.large)
          .help("Hides the translations and stops the text recognition. " + state.label(.overlay))
        }
        Button {
          state.showActivity.toggle()
        } label: {
          Label("Activity", systemImage: "list.bullet.rectangle")
        }
        .controlSize(.large)
        .help(state.showActivity ? "Hide what Ludoglot is doing" : "Show what Ludoglot is doing")
        action
      }
      if state.showActivity {
        Divider()
        ActivityList(log: state.activity)
      }
    }
    .toggleStyle(.checkbox)
    .padding(16)
    .frame(maxWidth: .infinity, alignment: .leading)
    .background(.bar)
  }

  private var layout: some View {
    HStack {
      Text(
        [
          "learning": "Deep analysis · Learning this screen…",
          "ready": "Screen · " + state.layoutScreen,
          "failed": "Deep analysis · Could not learn this screen",
        ][state.layoutState] ?? (state.manual || state.onInput
            ? "Deep analysis · New screens will be learned" : "Deep analysis · Screen not learned"))
      Spacer()
      if state.deepActive {
        Button(state.layoutState == "ready" ? "Learn again" : "Learn this screen") { state.learnAgain() }
          .disabled(state.layoutState == "learning" || state.suspended)
          .help("Learns the zones, the grouping and the colors of the screen in view.")
      }
    }.font(.callout)
  }

  private var consent: some View {
    Toggle(isOn: $state.consent) {
      let services = [state.translation, state.effectiveAnalysis].filter { $0.remote }.map(
        destination)
      Text(
        (state.translation.provider == "google" && !state.effectiveAnalysis.remote
          ? "Send recognized text to " : "Send text, glossary and context to ")
          + Array(Set(services)).sorted().joined(separator: ", ")
          + consentNote)
    }
  }

  private var action: some View {
    Button {
      if state.active { state.stop() } else { state.start() }
    } label: {
      Label(
        state.active ? "Stop" : "Start",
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
    if state.active { return state.suspended ? "Reading off" : "Translation active" }
    return state.busy ? "Downloading" : "Translation stopped"
  }

  private var symbol: String {
    if state.active { return "captions.bubble.fill" }
    return state.busy ? "arrow.down.circle" : "captions.bubble"
  }

  private func destination(_ choice: MacChoice) -> String {
    guard choice.provider == "compatible" else {
      return providerNames[choice.provider] ?? choice.provider
    }
    return choice.base.isEmpty ? "enter an API endpoint" : choice.base
  }
}

// MARK: - Window

@MainActor
private struct GamePane: View {
  @State private var confirmClear = false
  @ObservedObject var state: MacState

  var body: some View {
    Form {
      Group {
        if !state.permission { permission }
        Section("Window") {
          HStack {
            Picker("Game or video preview", selection: $state.selected) {
              Text("Choose a window").tag(UInt32(0))
              ForEach(state.windows) { Text($0.label).tag($0.id) }
            }
            .help(state.game?.label ?? "Choose a window")
            Button("Refresh list", systemImage: "arrow.clockwise") { state.refresh() }
              .labelStyle(.iconOnly)
              .help("Refresh list")
          }
          area
        }
        reading
        Section("Languages") {
          LabeledContent("Source language", value: "English")
          Picker("Translate to", selection: $state.target) {
            ForEach(languages, id: \.key) { Text($0.value).tag($0.key) }
          }
        }
        Section("Profile") {
          Picker("Profile", selection: $state.mode) {
            Text("No profile").tag("none")
            if let game = state.game, !game.automatic.isEmpty {
              Text("Automatic · " + game.owner).tag("auto")
            }
            Text("Choose by name").tag("manual")
          }
          if state.mode == "manual" {
            if !state.savedProfiles.isEmpty {
              Menu("Saved profiles") {
                ForEach(state.savedProfiles, id: \.self) { name in
                  Button(name) { state.profileName = name }
                }
              }
            }
            TextField(
              "Profile name", text: $state.profileName,
              prompt: Text("Use the same name to reopen it"))
          }
          if state.profile.isEmpty {
            Text("Without a profile, the glossary and learned screens are temporary.").foregroundStyle(.secondary)
          }
        }
        Section("Translation cache") {
          if state.profile.isEmpty {
            Text("Translations are reused until you stop. Choose a profile to keep them between sessions.")
          } else if state.cacheCount < 0 {
            Text("Saved translations unavailable. Only this session will be used.")
          } else {
            Picker("Keep on this Mac", selection: Binding(
              get: { state.cacheLimit }, set: { state.updateCache($0) }
            )) {
              Text("Session only").tag(0)
              Text("500 lines").tag(500)
              Text("5,000 lines").tag(5000)
              Text("20,000 lines").tag(20000)
            }
            if state.cacheLimit > 0 {
              HStack {
                Text("\(state.cacheCount) saved for this profile")
                Spacer()
                Button("Clear cache…") { confirmClear = true }
                  .disabled(state.cacheCount == 0)
                  .alert("Clear saved translations?", isPresented: $confirmClear) {
                    Button("Clear", role: .destructive) {
                      state.updateCache(state.cacheLimit, clear: true)
                    }
                    Button("Cancel", role: .cancel) {}
                  } message: {
                    Text("This clears all languages for this profile. Glossary and screens stay intact.")
                  }
              }
              Text("Least recently used lines are removed first. Session only erases saved translations.")
                .foregroundStyle(.secondary)
            } else {
              Text("Choose a limit to save translated text locally for this profile.")
                .foregroundStyle(.secondary)
            }
          }
        }
        .disabled(state.editingLocked)
      }
      .disabled(state.active || state.syncingTerms || state.changingCache)
    }
    .formStyle(.grouped)
  }

  private var permission: some View {
    Section {
      LabeledContent {
        Button("Request permission") { state.requestPermission() }
      } label: {
        Label("Screen Recording permission required", systemImage: "lock.shield")
        Text("macOS requires this to read text. Only the selected window is captured.")
      }
    }
  }

  @ViewBuilder private var area: some View {
    Picker("Area to read", selection: custom) {
      Text("Entire window").tag(false)
      Text("Custom").tag(true)
    }
    .pickerStyle(.segmented)
    .disabled(!state.permission || state.game == nil)
    if custom.wrappedValue {
      LabeledContent {
        Button("Edit area…", systemImage: "crop") { state.selectArea() }
          .disabled(!state.permission)
      } label: {
        let w = Int((state.area.width * 100).rounded())
        let h = Int((state.area.height * 100).rounded())
        Text("Selected area · \(w)% × \(h)%")
      }
    }
  }

  private var custom: Binding<Bool> {
    Binding(
      get: { state.band == "custom" },
      set: { custom in
        if custom {
          state.selectArea()
        } else {
          state.area = Selection.unit
          state.band = "whole"
        }
      })
  }

  private var reading: some View {
    Section("Reading") {
      Picker("When to translate", selection: $state.reading) {
        option("manual", "Manual", "Only when you press \(state.readLabel). Press again on a new page.")
        option("input", "On input", "After each key, click or controller button. For dialogue and menus.")
        option(
          "fast", "Automatic · Fast",
          "Looks at the window every 0.15 seconds. For subtitles. Uses the most power.")
        option("balanced", "Automatic · Balanced", "Looks every 0.35 seconds. For most games.")
        option(
          "eco", "Automatic · Power saver",
          "Looks once a second and sends fewer requests. Text appears a little later.")
        if state.reading == "custom" {
          option("custom", "Automatic · Custom", "Uses the times you set in Modes.")
        }
      }
      .pickerStyle(.radioGroup)
      if !state.manual {
        Toggle(isOn: delayed) {
          Text("Wait \(startDelay) seconds")
          Text("Time to return to the game after starting.")
        }
      }
      Toggle(isOn: $state.showStatus) {
        Text("Show status over the game")
        Text(
          "A small symbol at the top right while a page is translated, or the reason why it is not.")
      }
    }
  }

  private func option(_ tag: String, _ name: String, _ detail: String) -> some View {
    VStack(alignment: .leading, spacing: 1) {
      Text(name)
      Text(detail).font(.callout).foregroundStyle(.secondary)
        .fixedSize(horizontal: false, vertical: true)
    }
    .padding(.bottom, 4)
    .tag(tag)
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

// MARK: - Modes

@MainActor
private struct ModesPane: View {
  @State private var removing: MacModel?
  @ObservedObject var state: MacState

  var body: some View {
    Form {
      Group {
        Section {
          RoleFields(
            choice: $state.translation,
            providers: [
              "local", "google", "gemini", "claude", "openai", "compatible", "codex", "claude-code",
            ],
            local: state.models.filter { $0.id != "gemma-vision" },
            busy: state.busy
          ) { state.loadModels(.translation) }
          if state.translation.provider == "google" {
            Picker("Character limit per session", selection: $state.googleLimit) {
              ForEach([1000, 10000, 50000, 100000], id: \.self) { Text($0.formatted()).tag($0) }
              Text("Unlimited").tag(0)
            }
            Text("Counts attempted characters from Start to Stop. Google’s monthly usage is separate.")
              .font(.callout).foregroundStyle(.secondary)
          }
          if state.canLink {
            Toggle("Use this model for every task", isOn: $state.linked)
          }
        } header: {
          purpose("Translation", "Always needed. Translates the text read in the window.")
        }
        Section {
          if state.linked {
            Text("Uses the translation model.").foregroundStyle(.secondary)
          } else {
            RoleFields(
              choice: $state.analysis,
              providers: [
                "off", "local", "gemini", "claude", "openai", "compatible", "codex", "claude-code",
              ] + (state.canJoin || state.analysis.provider == "joint" ? ["joint"] : []),
              local: state.models.filter { $0.id != "hy-mt3" && $0.id != "gemma-vision" },
              busy: state.busy
            ) { state.loadModels(.analysis) }
          }
          if state.effectiveAnalysis.provider != "off" { ContextOptions(state: state) }
        } header: {
          purpose(
            "Context analysis",
            "Optional. Changes the words. A model takes notes on characters, places and the current scene, so that names and tone stay the same from one line to the next.")
        } footer: {
          if state.translation.provider == "local", state.analysis.provider == "local" {
            Text("Different local models need more memory.").foregroundStyle(.secondary)
              .frame(maxWidth: .infinity, alignment: .leading)
          }
        }
      }
      .disabled(state.active)
      ModeOptions(state: state)
      installation.disabled(state.active)
    }
    .formStyle(.grouped)
  }

  @ViewBuilder private var installation: some View {
    if state.busy {
      Section("Installation on this Mac") {
        ProgressView(value: state.progress) {
          Text("Downloading")
        } currentValueLabel: {
          Text(state.progress, format: .percent.precision(.fractionLength(0)))
        }
        LabeledContent("Incomplete files are never used.") {
          Button("Cancel download", role: .cancel) { state.cancelInstall() }
        }
      }
    } else {
      Section("Models on this Mac") {
        ForEach(state.models) { model in
          let roles = uses(model.id)
          LabeledContent {
            if model.present {
              Button("Remove", role: .destructive) { removing = model }
            }
            Button(model.installed ? "Verify" : "Install") { state.install(model.id) }
          } label: {
            Text(model.name)
            Text(
              (model.installed ? "Installed" : "Download") + " · " + size(model) + " · "
                + source(model.id))
            if !roles.isEmpty { Text(roles).foregroundStyle(Color.accentColor) }
          }
        }
      }.alert(
        "Remove this model?",
        isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }),
        presenting: removing
      ) { model in
        Button("Remove", role: .destructive) { state.uninstall(model.id) }
        Button("Cancel", role: .cancel) {}
      } message: { model in
        Text(
          model.id == "gemma-vision"
            ? "Only the Gemma vision component will be removed."
            : model.name + " · To use it again, reinstall it.")
      }
    }
  }

  private func source(_ id: String) -> String {
    if id.hasPrefix("gemma") { return "Google" }
    return id == "hy-mt3" ? "Tencent" : "Qwen"
  }
  private func uses(_ id: String) -> String {
    let assignments = [
      ("Translation", state.translation), ("Context", state.effectiveAnalysis),
    ] + (state.deepActive ? [("Deep analysis", state.effectiveReader)] : [])
    return assignments.compactMap { name, choice in
      guard choice.provider == "local" else { return nil }
      return choice.model == id || (name == "Deep analysis" && id == "gemma-vision") ? name : nil
    }.joined(separator: " · ")
  }

  private func size(_ model: MacModel) -> String {
    Int64(model.size).formatted(.byteCount(style: .file).locale(Locale(identifier: "en")))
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
    Picker("Service", selection: $choice.provider) {
      ForEach(providers, id: \.self) { Text(providerNames[$0] ?? $0).tag($0) }
    }
    switch choice.provider {
    case "off", "joint":
      EmptyView()
    case "google":
      SecureField(text: $choice.token, prompt: Text("Required")) {
        Text("Cloud Translation API key")
        Text("Kept in memory only. Google charges by character. Only recognized text is sent.")
      }
      Text("Translation only. Choose a separate model for Deep analysis.").font(.callout)
    case "codex", "claude-code":
      Text("Install the CLI and sign in first. Requests may use the network and your account quota.")
        .font(.callout)
      ModelPicker(selection: $choice.model, options: choice.models.map { ($0, $0) })
      TextField("Model ID", text: $choice.model)
    case "local":
      ModelPicker(
        selection: $choice.model,
        options: local.map { ($0.id, $0.installed ? "\($0.name) · installed" : $0.name) }
      )
      .disabled(busy)
    default:
      remote
    }
    if ["codex", "claude-code", "claude", "openai"].contains(choice.provider) {
      Picker("Reasoning effort", selection: $choice.effort) {
        Text("Default").tag("")
        if choice.extraEfforts { Text("None · no reasoning").tag("none") }
        ForEach(["low", "medium", "high", "xhigh"], id: \.self) { Text($0).tag($0) }
        if choice.extraEfforts { Text("max").tag("max") }
      }
      if ["claude", "openai"].contains(choice.provider) {
        Text("Leave Default for models that don’t support reasoning effort.")
          .font(.callout).foregroundStyle(.secondary)
      }
    }
  }

  @ViewBuilder private var remote: some View {
    if custom {
      TextField(text: $choice.base, prompt: Text(verbatim: "http://192.168.1.20:11434/v1")) {
        Text("API endpoint")
        Text("HTTP is only available on a local network without a token.")
      }
    }
    SecureField(text: $choice.token, prompt: Text(custom ? "Optional" : "Required")) {
      Text(custom ? "Token" : "API key")
      Text("Kept in memory only. Clear the field to remove it.")
    }
    LabeledContent {
      Button("Load models", action: load)
        .disabled(custom ? choice.base.isEmpty : choice.token.isEmpty)
    } label: {
      Text("Model list")
      Text("Contacts the service without sending dialogue.")
    }
    if !choice.models.isEmpty {
      ModelPicker(selection: $choice.model, options: choice.models.map { ($0, $0) })
    }
    TextField("Model ID", text: $choice.model, prompt: Text("Select a model or type its ID"))
  }

  private var custom: Bool { choice.provider == "compatible" }
}

@MainActor
private struct ModelPicker: View {
  @Binding var selection: String
  let options: [(id: String, label: String)]

  var body: some View {
    Picker("Model", selection: $selection) {
      // A picker needs a tag for every value, including an empty or hand-written ID.
      if !options.contains(where: { $0.id == selection }) {
        Text(selection.isEmpty ? "Choose a model" : selection).tag(selection)
      }
      ForEach(options, id: \.id) { Text($0.label).tag($0.id) }
    }
  }
}

/// The title of a mode, with what it is for.
@MainActor func purpose(_ title: String, _ detail: String) -> some View {
  VStack(alignment: .leading, spacing: 2) {
    Text(title)
    Text(detail).font(.callout).fontWeight(.regular).foregroundStyle(.secondary)
      .fixedSize(horizontal: false, vertical: true)
  }
}

// MARK: - Glossary

@MainActor
private struct GlossaryPane: View {
  @ObservedObject var state: MacState
  @FocusState private var focused: UUID?
  @State private var replacing = false

  var body: some View {
    if state.selected == 0 || state.profile.isEmpty {
      ContentUnavailableView(
        "No profile selected",
        systemImage: "gamecontroller",
        description: Text("Select a profile in Window to use the glossary.")
      )
    } else {
      ScrollViewReader { scroll in
        VStack(spacing: 0) {
          header(scroll)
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
        Text("Save before you start or change the game or language.")
          .font(.callout)
          .foregroundStyle(.secondary)
      }
      Spacer(minLength: 12)
      let proposals = state.proposals
      if !proposals.isEmpty {
        Menu("Suggestions · \(proposals.count)") {
          ForEach(proposals.keys.sorted(), id: \.self) { key in
            let value = proposals[key] ?? ""
            Button(key + " → " + value) {
              add(scroll, term: Term(source: key, target: value))
              state.suggestions.removeValue(forKey: key)
            }
          }
        }
        .fixedSize()
        .help("Choose a suggestion to add to your rules, then save.")
      }
      Button("Add", systemImage: "plus") { add(scroll) }
        .keyboardShortcut("n", modifiers: [.command, .shift])
      if state.glossaryAccess == .repair {
        Button("Replace…") { replacing = true }
          .disabled(state.terms.isEmpty)
          .confirmationDialog("Replace the unreadable glossary?", isPresented: $replacing) {
            Button("Replace", role: .destructive) { state.saveTerms(replace: true) }
            Button("Cancel", role: .cancel) {}
          } message: {
            Text("The new entries will replace every entry for the selected profile and language.")
          }
      } else {
        Button("Save") { state.saveTerms() }
          .keyboardShortcut("s", modifiers: .command)
      }
    }
    .padding(.horizontal, 20)
    .padding(.vertical, 12)
    .disabled(state.editingLocked)
  }

  private var empty: some View {
    ContentUnavailableView(
      "No terms yet",
      systemImage: "character.book.closed",
      description: Text(
        "Add names to keep in English or translate consistently.")
    )
  }

  private var rows: some View {
    Form {
      group("My rules", automatic: false)
      group("Added by the model", automatic: true)
    }
    .formStyle(.grouped)
    .disabled(state.editingLocked)
  }

  @ViewBuilder private func group(_ title: String, automatic: Bool) -> some View {
    let items = state.terms.filter { $0.automatic == automatic }
    if !items.isEmpty {
      Section {
        ForEach(items) { term in
          TermRow(term: binding(term), focused: $focused) {
            state.terms.removeAll { $0.id == term.id }
          }
          .id(term.id)
        }
      } header: {
        Text("\(title) · \(items.count)")
      } footer: {
        if automatic {
          Text("Edit a term or select Pin, then save to make it your own.")
        }
      }
    }
  }

  private var scope: String {
    let game = state.mode == "manual" ? state.profileName : state.game?.label ?? ""
    return "\(game) · \(state.languages[state.target] ?? state.target)"
  }

  private func add(_ scroll: ScrollViewProxy, term: Term = Term(source: "", target: "")) {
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
      TextField("English text", text: $term.source, prompt: Text("English text"))
        .labelsHidden()
        .focused(focused, equals: term.id)
      Toggle("Keep original", isOn: $keep)
        .toggleStyle(.checkbox)
        .fixedSize()
      TextField("Fixed translation", text: $term.target, prompt: Text("Fixed translation"))
        .labelsHidden()
        .disabled(keep)
      if term.automatic {
        Button("Pin") { term.automatic = false }
          .help("Move to my rules")
      }
      Button("Delete term", systemImage: "trash", role: .destructive, action: remove)
        .labelStyle(.iconOnly)
        .buttonStyle(.borderless)
        .help("Delete term")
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
