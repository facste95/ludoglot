import SwiftUI

struct MacChoice {
  var provider: String
  var model = ""
  var token = ""
  var base = ""
  var models: [String] = []
  var remote: Bool { provider != "off" && provider != "local" }
  var valid: Bool {
    if provider == "off" { return true }
    return !model.isEmpty
      && (!remote || (provider == "compatible" ? !base.isEmpty : !token.isEmpty))
  }
  var json: [String: String] {
    ["provider": provider, "model": model, "token": token, "base": base]
  }
  mutating func changed(from old: Self, local: String) {
    if provider != old.provider {
      self = MacChoice(provider: provider, model: provider == "local" ? local : "")
    } else if base != old.base {
      token = ""
      model = ""
      models = []
    } else if token != old.token {
      models = []
    }
  }
}

struct MacModel: Identifiable {
  let id: String
  let name: String
  let size: Int
  let installed: Bool
}
struct Term: Identifiable {
  let id = UUID()
  var source: String
  var target: String
}

@MainActor final class MacState: ObservableObject {
  @Published var windows: [GameWindow] = []
  @Published var selected: UInt32 = 0 {
    didSet {
      guard oldValue != selected else { return }
      mode = game?.automatic.isEmpty == false ? "auto" : "none"
      profileName = ""
      reload()
    }
  }
  @Published var languages = ["it": "Italiano"]
  @Published var target = "it" { didSet { reload() } }
  @Published var mode = "none" { didSet { reload() } }
  @Published var savedProfiles = UserDefaults.standard.stringArray(forKey: "namedProfiles") ?? []
  @Published var profileName = "" { didSet { reload() } }
  @Published var band = "bottom" { didSet { revoke() } }
  @Published var position = "top" { didSet { revoke() } }
  @Published var delay = 5 { didSet { revoke() } }
  @Published var offline = false
  @Published var consent = false
  @Published private var translator = MacChoice(provider: "local", model: "hy-mt3")
  @Published private var analyst = MacChoice(provider: "off")
  var translation: MacChoice {
    get { translator }
    set {
      var choice = newValue
      choice.changed(from: translator, local: "hy-mt3")
      translator = choice
      revoke()
    }
  }
  var analysis: MacChoice {
    get { analyst }
    set {
      var choice = newValue
      choice.changed(from: analyst, local: "qwen3")
      analyst = choice
      revoke()
    }
  }
  @Published var terms: [Term] = [] { didSet { if !active { revoke() } } }
  @Published var models: [MacModel] = []
  @Published var active = false
  @Published var busy = false
  @Published var progress = 0.0
  @Published var status = "Scegli una finestra per iniziare."
  @Published var permission = CGPreflightScreenCaptureAccess()
  @Published var shortcut = ""
  @Published var listing = false

  let engine = Engine()
  let overlay = SubtitlePanel()
  private var hotkey: Shortcut?
  private var timer: Timer?
  private var profileVersion = 0
  private var loadingProfile = false
  private var generation = 0
  private var reading = false
  private var pending = false
  private var paused = true
  private var ready = false
  private var deadline = Date()
  private var sessionWindow: GameWindow?
  var game: GameWindow? { windows.first { $0.id == selected } }
  var profile: String {
    if mode == "auto" { return game?.automatic ?? "" }
    let name = profileName.trimmingCharacters(in: .whitespacesAndNewlines)
    return mode == "manual" && !name.isEmpty ? "manual:" + name : ""
  }
  var managed: String {
    if translation.provider == "local" { return translation.model }
    return analysis.provider == "local" ? analysis.model : ""
  }
  var needsConsent: Bool { translation.remote || analysis.remote }
  var canStart: Bool {
    guard permission, game != nil, offline, !busy, !active, !listing, !loadingProfile,
      !needsConsent || consent, translation.valid, analysis.valid,
      mode != "manual" || !profile.isEmpty
    else { return false }
    if analysis.provider == "local" && (analysis.model == "hy-mt3" || analysis.model != managed) {
      return false
    }
    return managed.isEmpty || models.contains { $0.id == managed && $0.installed }
  }
  private func revoke() {
    offline = false
    consent = false
  }

  func open() {
    engine.failure = { [weak self] in
      guard let self else { return }
      self.reset()
      self.status = "Motore non disponibile. Riapri TranslateGame."
    }
    do { try engine.launch() } catch {
      engine.failure?()
      return
    }
    hotkey = Shortcut { [weak self] in
      guard let self else { return }
      if self.active {
        self.stop()
      } else if self.canStart {
        self.start()
      } else {
        NSApp.activate(ignoringOtherApps: true)
        NSApp.windows.first(where: { $0.canBecomeMain })?.makeKeyAndOrderFront(nil)
      }
    }
    if hotkey?.registered == true { shortcut = "⌃⌥T" }
    refresh()
    catalog()
    NSWorkspace.shared.notificationCenter.addObserver(
      self, selector: #selector(sleeping),
      name: NSWorkspace.willSleepNotification, object: nil)
  }
  @objc private func sleeping() { if active { stop() } }
  func refresh() {
    permission = CGPreflightScreenCaptureAccess()
    let current = game
    windows = GameWindow.visible()
    if game?.pid != current?.pid { selected = 0 }
  }
  func requestPermission() {
    _ = CGRequestScreenCaptureAccess()
    refresh()
    if !permission {
      status = "Consenti la registrazione schermo in Privacy e sicurezza e riapri TranslateGame."
      if let url = URL(
        string: "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")
      {
        NSWorkspace.shared.open(url)
      }
    }
  }

  private func catalog() {
    engine.send("catalog") { [weak self] reply in
      guard let self, let items = reply["models"] as? [Message] else { return }
      let names = ["hy-mt3": "Hy-MT3 1.8B", "qwen3": "Qwen3 0.6B", "gemma4-e2b": "Gemma 4 E2B"]
      self.models = items.compactMap { row in
        guard let id = row["id"] as? String, let size = row["size"] as? Int else { return nil }
        return MacModel(
          id: id, name: names[id] ?? id, size: size, installed: row["installed"] as? Bool == true)
      }
      let it = Locale(identifier: "it")
      for key in reply["targets"] as? [String] ?? [] {
        self.languages[key] = it.localizedString(forLanguageCode: key)?.capitalized ?? key
      }
      if self.busy { self.status = reply["message"] as? String ?? "" }
      self.busy = reply["busy"] as? Bool == true
      self.progress = reply["progress"] as? Double ?? 0
      if self.busy { DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { self.catalog() } }
    }
  }
  func install() {
    guard !busy, !managed.isEmpty, !active else { return }
    busy = true
    progress = 0
    engine.send("install", ["model": managed]) { _ in self.catalog() }
  }
  func cancelInstall() { engine.send("cancel") }
  func loadModels(analysis isAnalysis: Bool) {
    guard !listing, !active else { return }
    let choice = isAnalysis ? analysis : translation
    listing = true
    status = "Lettura dei modelli…"
    engine.send("models", ["choice": choice.json]) { reply in
      self.listing = false
      guard (isAnalysis ? self.analysis : self.translation).json == choice.json else {
        self.status = ""
        return
      }
      let list = (reply["models"] as? [String]) ?? []
      if isAnalysis { self.analysis.models = list } else { self.translation.models = list }
      self.status =
        list.isEmpty
        ? "Nessun modello disponibile. Verifica la chiave o inserisci l’ID." : "Elenco aggiornato."
    }
  }

  private func reload() {
    profileVersion += 1
    let version = profileVersion
    revoke()
    terms = []
    loadingProfile = !profile.isEmpty
    guard loadingProfile else { return }
    engine.send("profile", ["profile": profile, "target": target]) { reply in
      guard self.profileVersion == version else { return }
      self.loadingProfile = false
      guard let rules = reply["rules"] as? [String: String] else {
        self.status = "Glossario non leggibile."
        return
      }
      self.terms = rules.keys.sorted().map { Term(source: $0, target: rules[$0] ?? "") }
    }
  }
  func saveTerms() {
    guard !active, !loadingProfile, !profile.isEmpty else { return }
    var rules: [String: String] = [:]
    for term in terms {
      guard rules[term.source] == nil else {
        status = "Rimuovi le voci duplicate."
        return
      }
      rules[term.source] = term.target
    }
    revoke()
    let savedName =
      mode == "manual" ? profileName.trimmingCharacters(in: .whitespacesAndNewlines) : ""
    engine.send("save", ["profile": profile, "target": target, "rules": rules]) { reply in
      if reply["ok"] as? Bool == true && !savedName.isEmpty {
        self.savedProfiles.removeAll { $0 == savedName }
        if !rules.isEmpty { self.savedProfiles.append(savedName) }
        UserDefaults.standard.set(self.savedProfiles, forKey: "namedProfiles")
      }
      self.status =
        reply["ok"] as? Bool == true
        ? "Glossario salvato." : "Verifica voci vuote, duplicate o troppo lunghe."
    }
  }

  func start() {
    guard canStart, let game else { return }
    let ai: Message = [
      "translation": translation.json, "analysis": analysis.json, "consent": consent,
    ]
    let payload: Message = [
      "profile": profile, "offline": offline, "target": target,
      "model": managed.isEmpty ? "hy-mt3" : managed, "ai": ai,
    ]
    revoke()
    generation += 1
    let version = generation
    sessionWindow = game
    deadline = Date().addingTimeInterval(Double(delay))
    active = true
    status = "Avvio…"
    engine.send("start", payload) { [self] reply in
      guard self.generation == version else { return }
      self.handle(reply)
      guard self.active else { return }
      let timer = Timer(withTimeInterval: 0.23, repeats: true) { [weak self] _ in
        Task { @MainActor in self?.tick() }
      }
      self.timer = timer
      RunLoop.main.add(timer, forMode: .common)
    }
  }

  private func reset() {
    timer?.invalidate()
    timer = nil
    generation += 1
    pending = false
    active = false
    paused = true
    ready = false
    sessionWindow = nil
    overlay.hide()
    revoke()
  }
  func stop(_ message: String = "Traduzione fermata.") {
    reset()
    status = message
    engine.send("stop")
  }

  private func current() -> (GameWindow, Bool)? {
    guard let sessionWindow else { return nil }
    let rows = GameWindow.visible().filter { $0.pid == sessionWindow.pid }
    guard
      let row = rows.first(where: { $0.id == sessionWindow.id && $0.bundle == sessionWindow.bundle }
      )
    else { return nil }
    let focused =
      NSWorkspace.shared.frontmostApplication?.processIdentifier == row.pid
      && row.onScreen && GameWindow.front(pid: row.pid) == row.id
    return (row, focused)
  }

  private func handle(_ reply: Message) {
    guard reply["ok"] as? Bool == true, reply["active"] as? Bool == true else {
      catalog()
      stop(reply["message"] as? String ?? "Servizio interrotto.")
      return
    }
    ready = reply["loading"] as? Bool != true
    let message = reply["message"] as? String ?? ""
    if !message.isEmpty { status = message } else { status = "Lettura della finestra selezionata." }
    guard let (window, focused) = current(), focused, !paused else {
      overlay.hide()
      return
    }
    overlay.show(reply["text"] as? String ?? "", on: window.frame, position: position)
  }

  private func request(_ command: String, _ data: Message = [:]) {
    let version = generation
    pending = true
    engine.send(command, data) { reply in
      guard self.generation == version else { return }
      self.pending = false
      self.handle(reply)
    }
  }

  private func tick() {
    guard active else { return }
    guard let (window, focused) = current() else {
      stop("Finestra chiusa o non visibile.")
      return
    }
    if !ready {
      if !pending { request("status") }
      return
    }
    if deadline > Date() {
      status = "Attesa prima di leggere la finestra…"
      return
    }
    guard focused else {
      overlay.hide()
      if !paused {
        paused = true
        generation += 1
        pending = false
        engine.send("pause")
      }
      status = "In pausa. Porta in primo piano la finestra scelta."
      return
    }
    paused = false
    guard !reading, !pending else { return }
    let version = generation
    let region = band
    reading = true
    Task {
      let text = await Task.detached(priority: .userInitiated) {
        WindowOCR.read(window, band: region)
      }.value
      reading = false
      guard version == generation, active, !paused, current()?.1 == true else { return }
      guard let text else {
        stop("Finestra non leggibile. Verifica il permesso di registrazione.")
        return
      }
      request("feed", ["text": text])
    }
  }
}

@main struct TranslateGame: App {
  @StateObject private var state = MacState()
  var body: some Scene {
    Window("TranslateGame", id: "main") {
      SettingsView(state: state)
        .onAppear {
          state.open()
          NSApp.activate(ignoringOtherApps: true)
        }
        .onDisappear {
          if state.active { state.stop() }
          NSApp.terminate(nil)
        }
        .onReceive(
          NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)
        ) { _ in
          state.engine.quit()
        }
    }.defaultSize(width: 840, height: 660)
  }
}
