import SwiftUI

struct MacChoice {
  var provider: String
  var effort = ""
  var model = ""
  var token = ""
  var base = ""
  var models: [String] = []
  var remote: Bool { !["off", "local", "joint"].contains(provider) }
  var valid: Bool {
    if ["off", "joint"].contains(provider) { return true }
    return !model.isEmpty
      && (!remote || ["codex", "claude-code"].contains(provider)
        || (provider == "compatible" ? !base.isEmpty : !token.isEmpty))
  }
  var json: [String: String] {
    ["provider": provider, "model": model, "token": token, "base": base, "effort": effort]
  }
  mutating func changed(from old: Self, local: String) {
    if provider != old.provider {
      self = MacChoice(provider: provider, model: provider == "local" ? local : "")
      if provider == "codex" { models = ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6-luna"] }
      if provider == "claude-code" { models = ["sonnet", "opus", "haiku", "claude-fable-5-2"] }
      if !models.isEmpty { model = models[0] }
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
      band = mode == "none" ? "whole" : "bottom"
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
  @Published var extras = Extras() { didSet { revoke() } }
  @Published var imageConsent = false
  @Published var regions: [Message] = []
  @Published var layout = ""
  @Published var suggestions: [String: String] = [:]
  @Published private var visualModel = MacChoice(provider: "off")
  var graphics: MacChoice {
    get { visualModel }
    set {
      var c = newValue
      c.changed(from: visualModel, local: "gemma4-e2b")
      visualModel = c
      revoke()
    }
  }
  var canJoin: Bool { translation.remote || translation.model != "hy-mt3" }
  var visualEnabled: Bool { extras.display != "classic" && graphics.provider != "off" }
  var needsImages: Bool { visualEnabled && graphics.remote }
  var required: Set<String> {
    var models = Set([translation, analysis].filter { $0.provider == "local" }.map { $0.model })
    if visualEnabled && graphics.provider == "local" {
      models.remove("gemma4-e2b")
      models.insert("gemma-vision")
    }
    return models
  }
  var translation: MacChoice {
    get { translator }
    set {
      var choice = newValue
      choice.changed(from: translator, local: "hy-mt3")
      if translator.remote != choice.remote {
        extras.timing["translation"] = choice.remote ? [1000, 60] : [0, 25]
      }
      translator = choice
      if !canJoin && analyst.provider == "joint" { analyst = MacChoice(provider: "off") }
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
    if visualEnabled && (!graphics.valid || (graphics.remote && !imageConsent)) { return false }
    if analysis.provider == "joint" && !canJoin { return false }
    return required.isSubset(of: Set(models.filter { $0.installed }.map { $0.id }))
  }
  private func revoke() {
    imageConsent = false
    offline = false
    consent = false
  }
  private var sendPicture = false
  private var lastSource = ""
  private var page = 0
  private var readings = 0
  private var pageShown: Date?
  private var nextRead = Date.distantPast
  func analyze() {
    guard active, visualEnabled else { return }
    engine.send("analyze")
    status = "Analisi richiesta. Torna alla finestra scelta."
  }
  func correct(_ items: [Message]) {
    guard active else { return }
    engine.send("correct", ["layout": layout, "regions": items]) { reply in
      self.status =
        reply["ok"] as? Bool == true ? "Stili aggiornati." : "Verifica i valori dello stile."
      if reply["ok"] as? Bool == true { self.regions = items }
    }
  }
  private func restore(_ data: Message) {
    func choice(_ name: String, _ fallback: MacChoice) -> MacChoice {
      guard let c = data[name] as? [String: String], let provider = c["provider"] else {
        return fallback
      }
      var v = MacChoice(provider: provider)
      v.changed(from: MacChoice(provider: ""), local: "")
      let old = ["translation": translator, "analysis": analyst, "graphics": visualModel][name]
      if let old, old.provider == provider { v = old }
      v.model = c["model"] ?? ""
      v.effort = c["effort"] ?? ""
      return v
    }
    translator = choice("translation", MacChoice(provider: "local", model: "hy-mt3"))
    analyst = choice("analysis", MacChoice(provider: "off"))
    visualModel = choice("graphics", MacChoice(provider: "off"))
    extras = Extras()
    extras.restore(data)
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
      guard let self, var items = reply["models"] as? [Message] else { return }
      if var vision = reply["vision"] as? Message {
        vision["id"] = "gemma-vision"
        items.append(vision)
      }
      let names = [
        "hy-mt3": "Hy-MT3 1.8B", "qwen3": "Qwen3 0.6B", "gemma4-e2b": "Gemma 4 E2B",
        "gemma-vision": "Gemma 4 E2B + visione",
      ]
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
  func install(_ model: String) {
    guard !busy, required.contains(model), !active else { return }
    busy = true
    progress = 0
    engine.send("install", ["model": model]) { _ in self.catalog() }
  }
  func cancelInstall() { engine.send("cancel") }
  func loadModels(analysis isAnalysis: Bool, visual: Bool = false) {
    guard !listing, !active else { return }
    let choice = visual ? graphics : isAnalysis ? analysis : translation
    listing = true
    status = "Lettura dei modelli…"
    engine.send("models", ["choice": choice.json]) { reply in
      self.listing = false
      guard
        (visual ? self.graphics : isAnalysis ? self.analysis : self.translation).json == choice.json
      else {
        self.status = ""
        return
      }
      let list = (reply["models"] as? [String]) ?? []
      if visual {
        self.graphics.models = list
      } else if isAnalysis {
        self.analysis.models = list
      } else {
        self.translation.models = list
      }
      self.status =
        list.isEmpty
        ? "Nessun modello disponibile. Verifica la chiave o inserisci l’ID." : "Elenco aggiornato."
    }
  }

  private var lastProfile = ""
  private func reload() {
    profileVersion += 1
    let version = profileVersion
    revoke()
    terms = []
    suggestions = [:]
    if lastProfile != profile {
      lastProfile = profile
      if profile.isEmpty { extras.visual.removeAll { $0 == "save" } }
    }
    loadingProfile = !profile.isEmpty
    guard loadingProfile else { return }
    engine.send("profile", ["profile": profile, "target": target]) { reply in
      guard self.profileVersion == version else { return }
      self.loadingProfile = false
      guard let rules = reply["rules"] as? [String: String] else {
        self.status = "Glossario non leggibile."
        return
      }
      if let saved = reply["options"] as? Message, !saved.isEmpty { self.restore(saved) }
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
    var ai: Message = [
      "translation": translation.json, "analysis": analysis.json, "consent": consent,
    ]
    ai.merge(extras.json) { _, v in v }
    ai["graphics"] = visualEnabled ? graphics.json : MacChoice(provider: "off").json
    ai["imageConsent"] = imageConsent
    nextRead = Date.distantPast
    sendPicture = false
    lastSource = ""
    page = 0
    pageShown = nil
    regions = []
    layout = ""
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
      if mode == "manual" {
        let name = profileName.trimmingCharacters(in: .whitespacesAndNewlines)
        if !savedProfiles.contains(name) {
          savedProfiles.append(name)
          UserDefaults.standard.set(savedProfiles, forKey: "namedProfiles")
        }
      }
      let timer = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in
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
    lastSource = ""
    pageShown = nil
    overlay.hide()
    revoke()
  }
  func stop(_ message: String = "Traduzione fermata.") {
    reset()
    status = message
    engine.send("stop") { [weak self] reply in
      guard let self, !self.active else { return }
      if let rules = reply["rules"] as? [String: String] {
        self.terms = rules.keys.sorted().map { Term(source: $0, target: rules[$0] ?? "") }
      }
    }
    regions = []
    layout = ""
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
    if let items = reply["regions"] as? [Message] {
      regions = items
      layout = reply["layout"] as? String ?? ""
    }
    if let picks = reply["suggestions"] as? [String: String] { suggestions = picks }
    sendPicture = reply["picture"] as? Bool == true
    ready = reply["loading"] as? Bool != true
    let message = reply["message"] as? String ?? ""
    if !message.isEmpty { status = message } else { status = "Lettura della finestra selezionata." }
    guard let (window, focused) = current(), focused, !paused else {
      overlay.hide()
      return
    }
    let output = reply["text"] as? String ?? ""
    if readings >= 2 && !output.isEmpty && pageShown == nil { pageShown = Date() }
    overlay.show(
      output, on: window.frame, position: position, style: reply["style"] as? Message, band: band,
      mode: extras.display)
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
      if !status.hasPrefix("Analisi richiesta") && !status.hasPrefix("Stili")
        && !status.hasPrefix("Verifica i valori") && !status.hasPrefix("Formato")
      {
        status = "In pausa. Porta in primo piano la finestra scelta."
      }
      return
    }
    paused = false
    guard !reading, !pending else { return }
    if Date() < nextRead {
      request("status")
      return
    }
    let timing = extras.timing["ocr"] ?? [250, 4]
    nextRead = Date().addingTimeInterval(Double(timing[0]) / 1000)
    let version = generation
    let region = band
    let withPicture = sendPicture && visualEnabled
    reading = true
    Task {
      let result = await Task.detached(priority: .userInitiated) {
        WindowOCR.scan(window, band: region, picture: withPicture, timeout: timing[1])
      }.value
      reading = false
      guard version == generation, active, !paused, current()?.1 == true else { return }
      guard let result else {
        stop("Finestra non leggibile. Verifica il permesso di registrazione.")
        return
      }
      if result.timedOut {
        status = "OCR lento. Aumenta il tempo massimo."
        overlay.hide()
        return
      }
      let pages = TextPages.split(result.text)
      if result.text != lastSource {
        lastSource = result.text
        page = 0
        readings = 0
        pageShown = nil
      } else if pages.count > 1, let since = pageShown, Date().timeIntervalSince(since) > 10 {
        page = (page + 1) % pages.count
        readings = 0
        pageShown = nil
      }
      readings += 1
      var payload: Message = ["text": pages[page], "band": region, "box": result.box]
      if let png = result.png, png.utf8.count <= 5 * 1024 * 1024 { payload["image"] = png }
      request("feed", payload)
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
