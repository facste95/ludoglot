import SwiftUI

struct MacChoice {
  var provider: String
  var effort = ""
  var model = ""
  var token = ""
  var base = ""
  var models: [String] = []
  var remote: Bool { !["off", "local", "joint"].contains(provider) }
  var extraEfforts: Bool {
    (provider == "openai" && model == "gpt-6-luna")
      || (provider == "claude" && model == "claude-haiku-5-5")
  }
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
      if provider == "google" { model = "nmt" }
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
    if !extraEfforts && ["none", "max"].contains(effort) { effort = "" }
  }
}

struct MacModel: Identifiable {
  let id: String
  let name: String
  let size: Int
  let installed: Bool
  let present: Bool
}
struct Term: Identifiable {
  private(set) var id = UUID()
  // Keep the row in its section until the user finishes typing.
  var source: String { didSet { if source != oldValue { edited = true } } }
  var target: String { didSet { if target != oldValue { edited = true } } }
  var automatic = false
  private(set) var edited = false
}

@MainActor final class MacState: ObservableObject {
  @Published var windows: [GameWindow] = []
  @Published var selected: UInt32 = 0 {
    didSet {
      guard oldValue != selected else { return }
      lastOutcome = ""
      status =
        game == nil ? "Choose a window to get started." : "Allow reading to start."
      mode = game?.automatic.isEmpty == false ? "auto" : "none"
      band = "whole"
      area = Selection.unit
      profileName = ""
      reload()
    }
  }
  @Published var languages = ["it": "Italian"]
  @Published var target = "it" { didSet { if oldValue != target { reload() } } }
  @Published var mode = "none" { didSet { reload() } }
  @Published private(set) var cacheLimit = 0
  @Published private(set) var cacheCount = 0
  @Published private(set) var changingCache = false
  @Published var savedProfiles = UserDefaults.standard.stringArray(forKey: "namedProfiles") ?? []
  @Published var profileName = "" { didSet { reload() } }
  @Published var area = Selection.unit { didSet { revoke() } }
  @Published var band = "whole" { didSet { revoke() } }
  @Published var delay = 5 { didSet { revoke() } }
  @Published var accurateOCR = false { didSet { revoke() } }
  @Published var manual = false { didSet { revoke() } }
  /// Reads after each key, click or controller button instead of at regular intervals.
  @Published var onInput = false { didSet { revoke() } }
  /// Learns the zones of each new screen: what they are, how to group them and their colours.
  @Published var deep = false {
    didSet {
      guard deep != oldValue else { return }
      // The service that already translates is the simplest first choice.
      if deep && !linked && layoutModel.provider == "off" && translator.remote && canLink {
        layoutModel = translator
      }
      revoke()
    }
  }
  @Published private(set) var shortcuts = Shortcuts.standard
  @Published private(set) var controllers: [String] = []
  /// Off for a while: no reading and no translation in view, with the session still open.
  @Published private(set) var suspended = false
  @Published var offline = false
  @Published var googleLimit = 10000 { didSet { revoke() } }
  @Published private(set) var googleUsage = ""
  @Published var consent = false
  @Published private var translator = MacChoice(provider: "local", model: "hy-mt3")
  @Published private var analyst = MacChoice(provider: "off")
  @Published var extras = Extras() { didSet { revoke() } }
  @Published var imageConsent = false
  /// What the engine knows about the screen of this session: new, learning, ready or failed.
  @Published private(set) var layoutState = ""
  @Published private(set) var layoutCount = 0
  @Published private(set) var layoutScreen = ""
  @Published var screens: [LearnedScreen] = []
  @Published var suggestions: [String: String] = [:]
  @Published private var layoutModel = MacChoice(provider: "off")
  var reader: MacChoice {
    get { layoutModel }
    set {
      var c = newValue
      c.changed(from: layoutModel, local: "gemma4-e2b")
      layoutModel = c
      revoke()
    }
  }
  @Published var linked = false { didSet { revoke() } }
  var canLink: Bool { translation.provider != "google" && (translation.remote || translation.model == "gemma4-e2b") }
  var effectiveReader: MacChoice { linked ? translation : reader }
  var effectiveAnalysis: MacChoice { linked ? MacChoice(provider: "joint") : analysis }
  var canJoin: Bool { translation.provider != "google" && (translation.remote || translation.model != "hy-mt3") }
  var deepActive: Bool { deep }
  var needsImages: Bool { deepActive && effectiveReader.remote }
  var required: Set<String> {
    var models = Set(
      [translation, effectiveAnalysis].filter { $0.provider == "local" }.map { $0.model })
    if deepActive && effectiveReader.provider == "local" {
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
        extras.changeProvider(fromRemote: translator.remote, preset: activePreset)
      }
      translator = choice
      if !canLink { linked = false }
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
  private var keepNoticeOnPause = false
  @Published var status = "Choose a window to get started." {
    didSet { keepNoticeOnPause = false }
  }
  private func showNotice(_ message: String) {
    status = message
    keepNoticeOnPause = true
  }
  @Published private(set) var lastOutcome = ""
  @Published var permission = CGPreflightScreenCaptureAccess()
  @Published private(set) var sessionShortcut = false
  @Published var listing = false

  let engine: Engine
  /// The current state of the session window and whether it has the focus.
  var locate: (GameWindow) -> (GameWindow, Bool)? = MacState.find
  var scan = WindowOCR.scan
  private static func anotherInstance() -> Bool {
    guard let id = Bundle.main.bundleIdentifier else { return false }
    return NSRunningApplication.runningApplications(withBundleIdentifier: id)
      .contains { $0.processIdentifier != getpid() && !$0.isTerminated }
  }
  var duplicate: () -> Bool = MacState.anotherInstance
  @Published private(set) var otherCopy = false

  @discardableResult
  func checkCopies() -> Bool {
    let conflict = duplicate()
    guard conflict != otherCopy else { return !conflict }
    otherCopy = conflict
    if otherCopy {
      if active { stop() }
      if busy { cancelInstall() }
      revoke()
    }
    return !otherCopy
  }

  let pageOverlay = PageOverlay()
  private let pads = Controllers()
  /// False in the checks, which must not touch the shortcuts of the user.
  private var listening = false
  /// Receives the buttons of a controller while the user records a combination.
  private var recordPad: (([String]) -> Void)?
  private var recorded: Set<String> = []
  private var hotkey: Shortcut?
  private var sessionKeys: [Shortcut] = []
  var inputs: () -> UInt64 = InputCounter.total
  private var inputCount: UInt64 = 0
  private var lastInput = Date.distantPast
  private var inputsSince = Date.distantPast
  /// How many more times to look at the screen after an input, and how many were already made.
  private var looks = 0
  private var looked = 0
  private var changedSinceInput = false
  private var idleStatus = ""  // Shown in manual mode while no translation is requested.
  private var timer: Timer?
  private var profileVersion = 0
  @Published private var loadingProfile = false
  @Published private(set) var syncingTerms = false
  enum GlossaryAccess { case ready, stale, repair }
  @Published private(set) var glossaryAccess = GlossaryAccess.ready
  var editingLocked: Bool {
    active || changingCache || loadingProfile || syncingTerms || glossaryAccess == .stale
  }
  var proposals: [String: String] {
    let used = Set(terms.map { $0.source.lowercased() })
    return suggestions.filter { !used.contains($0.key.lowercased()) }
  }
  private var generation = 0
  // A cancelled read still occupies Vision until it returns, even across sessions.
  private var scanVersion: Int?
  // A local failure or pause can leave the engine with the previous page's counters.
  private var outcomeIsCurrent = false
  private var pending = false
  private var paused = true
  private var ready = false
  private var deadline = Date()
  private var sessionWindow: GameWindow?
  init(engine: Engine? = nil) { self.engine = engine ?? Engine() }

  var game: GameWindow? { windows.first { $0.id == selected } }
  var profile: String {
    if mode == "auto" { return game?.automatic ?? "" }
    let name = profileName.trimmingCharacters(in: .whitespacesAndNewlines)
    return mode == "manual" && !name.isEmpty ? "manual:" + name : ""
  }
  var managed: String {
    if translation.provider == "local" { return translation.model }
    return effectiveAnalysis.provider == "local" ? effectiveAnalysis.model : ""
  }
  var needsConsent: Bool { translation.remote || effectiveAnalysis.remote }
  var configurationIssue: String? {
    if mode == "manual" && profile.isEmpty { return "Enter a profile name." }
    if glossaryAccess != .ready { return "Check the glossary or choose another profile." }
    if effectiveAnalysis.provider == "joint" && !canJoin {
      return "Choose a separate context model or turn context off."
    }
    if deepActive && effectiveReader.provider == "off" {
      return "Choose the Deep analysis model in Modes."
    }
    if !translation.valid || !effectiveAnalysis.valid || (deepActive && !effectiveReader.valid)
      || (linked && !canLink)
    {
      return "Finish setup in Modes."
    }
    let missing = required.subtracting(models.filter { $0.installed }.map { $0.id })
    if !missing.isEmpty {
      let names = models.filter { missing.contains($0.id) }.map { $0.name }
      return names.isEmpty
        ? "Check the model list in Modes."
        : "Install in Modes · " + names.joined(separator: ", ")
    }
    return nil
  }
  var canStart: Bool {
    permission && game != nil && offline && !busy && !listing && !editingLocked
      && (!needsConsent || consent) && (!needsImages || imageConsent) && configurationIssue == nil
  }
  private func revoke() {
    imageConsent = false
    offline = false
    consent = false
  }
  /// The last page read, until the engine says whether it needs to learn its layout.
  private var picture: CGImage?
  private var warmed = false
  var warm: () -> Void = WindowOCR.warm
  private var nextRead = Date.distantPast
  func preset(_ name: String) {
    extras.timing = Extras.pace(name, remote: translation.remote)
  }

  func selectArea() {
    guard !active, permission, let source = game, let host = NSApp.mainWindow else { return }
    let unavailable = "Window unavailable. Refresh the list."
    guard let (target, _) = locate(source) else {
      status = unavailable
      return
    }
    revoke()
    // Show a frozen copy of only the selected surface so other windows cannot
    // obscure the choice. This local preview never reaches the model.
    guard let frame = selectedFrame(target.id) else {
      status = "Could not read the window. Check Screen Recording permission."
      return
    }
    let picker = AreaPicker(target: target) { [weak self] crop in
      guard let self, let crop, selected == target.id else { return }
      guard locate(target) != nil else {
        status = unavailable
        return
      }
      area = crop
      band = "custom"
      status = "Area selected."
    }
    picker.preview = NSImage(cgImage: frame, size: target.frame.size)
    picker.present(previous: band == "custom" ? area : nil)
    host.makeKeyAndOrderFront(nil)
  }

  func uninstall(_ model: String) {
    guard checkCopies(), !busy, !active else { return }
    busy = true
    engine.send("uninstall", ["model": model]) { reply in
      self.busy = false
      self.status = reply["ok"] as? Bool == true ? "Model removed." : "Could not remove the model."
      self.catalog()
    }
  }

  func learnAgain() {
    guard active, deepActive else { return }
    engine.send("learn")
    if manual {
      showNotice("Press \(readLabel) to learn this screen again.")
    } else {
      followNow()
    }
  }
  private func readCache(_ reply: Message) {
    cacheLimit = reply["cacheLimit"] as? Int ?? 0
    cacheCount = reply["cacheCount"] as? Int ?? 0
  }

  func updateCache(_ limit: Int, clear: Bool = false) {
    guard !editingLocked, !profile.isEmpty else { return }
    let version = profileVersion
    changingCache = true
    engine.send("cache", ["profile": profile, "limit": limit, "clear": clear]) { reply in
      self.changingCache = false
      guard version == self.profileVersion else { return }
      guard reply["ok"] as? Bool == true else {
        self.showNotice("Could not update the translation cache.")
        return
      }
      self.readCache(reply)
    }
  }

  func loadScreens() {
    guard !active, !profile.isEmpty else { return }
    let version = profileVersion
    engine.send("screens", ["profile": profile]) { reply in
      guard version == self.profileVersion, let rows = reply["screens"] as? [Message] else { return }
      self.screens = rows.map { LearnedScreen(data: $0) }
      self.layoutCount = rows.count
    }
  }

  func saveScreens() {
    guard !active, !profile.isEmpty else { return }
    layoutCount = screens.count
    engine.send("saveScreens", ["profile": profile, "screens": screens.map(\.data)]) { reply in
      if reply["ok"] as? Bool != true { self.showNotice("Could not save the screens.") }
    }
  }

  private func restore(_ data: Message) {
    func choice(_ name: String, _ fallback: MacChoice) -> MacChoice {
      guard let c = data[name] as? [String: String], let provider = c["provider"] else {
        return fallback
      }
      var v = MacChoice(provider: provider)
      v.changed(from: MacChoice(provider: ""), local: "")
      let old = ["translation": translator, "analysis": analyst, "layout": layoutModel][name]
      if let old, old.provider == provider { v = old }
      v.model = c["model"] ?? ""
      v.effort = c["effort"] ?? ""
      return v
    }
    googleLimit = data["googleLimit"] as? Int ?? 10000
    translator = choice("translation", MacChoice(provider: "local", model: "hy-mt3"))
    analyst = choice("analysis", MacChoice(provider: "off"))
    layoutModel = choice("layout", MacChoice(provider: "off"))
    extras = Extras()
    extras.restore(data)
    linked = data["linked"] as? Bool == true && canLink
    deep = data["deep"] as? Bool == true
    let reading = data["reading"] as? Message ?? [:]
    manual = reading["manual"] as? Bool ?? manual
    onInput = !manual && reading["input"] as? Bool ?? (onInput && !manual)
    accurateOCR = reading["accurate"] as? Bool ?? accurateOCR
    // Up to 0.3.0 each profile had its own reading shortcut, among three letters.
    if let key = ["g": HotKey.g, "y": .y][reading["key"] as? String ?? ""],
      shortcuts[.translate] == Shortcuts.standard[.translate]
    {
      setKey(key, for: .translate)
    }
    if let n = reading["area"] as? [Double], n.count == 4 {
      area = CGRect(x: n[0], y: n[1], width: n[2], height: n[3])
      band = "custom"
    }
  }

  func open() {
    engine.failure = { [weak self] in
      guard let self else { return }
      self.loadingProfile = false
      self.syncingTerms = false
      self.reset()
      self.status = "Engine unavailable. Reopen Ludoglot."
    }
    do { try engine.launch() } catch {
      engine.failure?()
      return
    }
    shortcuts = Shortcuts(saved: UserDefaults.standard.dictionary(forKey: "shortcuts"))
    listening = true
    registerSession()
    pads.changed = { [weak self] in
      guard let self else { return }
      controllers = pads.names
    }
    pads.pressed = { [weak self] held, new in self?.pressed(held, new) }
    pads.start()
    refresh()
    catalog()
    NSWorkspace.shared.notificationCenter.addObserver(
      self, selector: #selector(sleeping),
      name: NSWorkspace.willSleepNotification, object: nil)
  }

  // MARK: Shortcuts

  private func toggleSession() {
    if active {
      stop()
      return
    }
    start()
    if !active {
      NSApp.activate(ignoringOtherApps: true)
      NSApp.windows.first(where: { $0.canBecomeMain })?.makeKeyAndOrderFront(nil)
    }
  }

  private func registerSession() {
    hotkey = nil
    hotkey = shortcuts[.session].key.map { Shortcut($0) { [weak self] in self?.toggleSession() } }
    sessionShortcut = hotkey?.registered == true
  }

  private func perform(_ action: ShortcutAction) {
    switch action {
    case .session: toggleSession()
    case .translate: translateNow()
    case .overlay: toggleOverlay()
    }
  }

  private func pressed(_ held: Set<String>, _ new: Set<String>) {
    if let finish = recordPad {
      recorded.formUnion(new)
      if held.isEmpty && !recorded.isEmpty { finish(recorded.sorted()) }
      return
    }
    guard !new.isEmpty, !otherCopy else { return }
    for action in ShortcutAction.allCases {
      let pad = Set(shortcuts[action].pad)
      if pad.isSubset(of: held) && !pad.isDisjoint(with: new) { perform(action) }
    }
  }

  /// While a combination is being recorded, no shortcut must act on it.
  func beginRecording(pad: (([String]) -> Void)? = nil) {
    hotkey = nil
    recorded = []
    recordPad = pad.map { finish in { [weak self] in
      self?.endRecording()
      finish($0)
    } }
  }
  func endRecording() {
    recordPad = nil
    registerSession()
  }

  /// Returns why the combination cannot be used, if there is a reason.
  @discardableResult
  func setKey(_ key: HotKey?, for action: ShortcutAction) -> String? {
    if let key {
      if let other = shortcuts.conflict(key, for: action) { return "Already used by “\(other.title)”." }
      if key.usedBySystem { return "macOS already uses \(key.label)." }
    }
    shortcuts[action].key = key
    saveShortcuts()
    return nil
  }
  @discardableResult
  func setPad(_ pad: [String], for action: ShortcutAction) -> String? {
    if !pad.isEmpty, let other = shortcuts.conflict(pad, for: action) {
      return "Too similar to the combination of “\(other.title)”."
    }
    shortcuts[action].pad = pad
    saveShortcuts()
    return nil
  }
  func resetShortcuts() {
    shortcuts = .standard
    saveShortcuts()
  }
  private func saveShortcuts() {
    guard listening else { return }
    UserDefaults.standard.set(shortcuts.saved, forKey: "shortcuts")
    registerSession()
  }
  func label(_ action: ShortcutAction) -> String {
    let combination = shortcuts[action]
    return combination.key?.label
      ?? (combination.pad.isEmpty ? "" : Controllers.label(combination.pad))
  }
  var readLabel: String { label(.translate).isEmpty ? "the Translate button" : label(.translate) }

  // MARK: Session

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
      status = "Allow Screen Recording in Privacy & Security, then reopen Ludoglot."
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
        "qwen3-1.7b": "Qwen3 1.7B", "qwen3-4b": "Qwen3 4B",
        "hy-mt3": "Hy-MT3 1.8B", "qwen3": "Qwen3 0.6B", "gemma4-e2b": "Gemma 4 E2B",
        "gemma-vision": "Gemma 4 E2B + vision",
      ]
      self.models = items.compactMap { row in
        guard let id = row["id"] as? String, let size = row["size"] as? Int else { return nil }
        return MacModel(
          id: id, name: names[id] ?? id, size: size, installed: row["installed"] as? Bool == true,
          present: row["present"] as? Bool == true)
      }
      let english = Locale(identifier: "en")
      for key in reply["targets"] as? [String] ?? [] {
        self.languages[key] = english.localizedString(forLanguageCode: key)?.capitalized ?? key
      }
      if self.busy { self.status = reply["message"] as? String ?? "" }
      self.busy = reply["busy"] as? Bool == true
      self.progress = reply["progress"] as? Double ?? 0
      if self.busy { DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { self.catalog() } }
    }
  }
  func install(_ model: String) {
    guard checkCopies(), !busy, models.contains(where: { $0.id == model }), !active else { return }
    busy = true
    progress = 0
    engine.send("install", ["model": model]) { _ in self.catalog() }
  }
  func cancelInstall() { engine.send("cancel") }
  enum Role { case translation, analysis, layout }
  private static let choices: [Role: ReferenceWritableKeyPath<MacState, MacChoice>] = [
    .translation: \.translation, .analysis: \.analysis, .layout: \.reader,
  ]
  func loadModels(_ role: Role) {
    guard !listing, !active, let path = Self.choices[role] else { return }
    let choice = self[keyPath: path]
    listing = true
    status = "Loading models…"
    engine.send("models", ["choice": choice.json]) { reply in
      self.listing = false
      guard self[keyPath: path].json == choice.json else {
        self.status = ""
        return
      }
      let list = (reply["models"] as? [String]) ?? []
      self[keyPath: path].models = list
      self.status =
        list.isEmpty
        ? "No models available. Check the key or enter a model ID." : "Model list updated."
    }
  }

  private var lastProfile = ""
  // Options belong to the profile. A glossary failure only affects one language.
  private var optionsLoaded = false
  private var anonymousBase = BaseStyle()
  private var lastRules: [String: String] = [:]
  private var lastAutomatic: Set<String> = []
  private var drafts: [String: Message] = [:]
  private var options: Message {
    var data = extras.json
    for (name, value) in [
      ("translation", translator), ("analysis", analyst), ("layout", layoutModel),
    ] {
      data[name] = ["provider": value.provider, "model": value.model, "effort": value.effort]
    }
    data["googleLimit"] = googleLimit
    data["linked"] = linked
    data["deep"] = deep
    var reading: Message = ["manual": manual, "accurate": accurateOCR, "input": onInput]
    if band == "custom" { reading["area"] = area.fractions }
    data["reading"] = reading
    return data
  }
  private func switchProfile() {
    guard lastProfile != profile else { return }
    if lastProfile.isEmpty {
      anonymousBase = extras.baseStyle
    } else {
      if optionsLoaded { drafts[lastProfile] = options }
    }
    optionsLoaded = false
    lastProfile = profile
    extras.baseStyle = profile.isEmpty ? anonymousBase : BaseStyle()
  }

  private func reload() {
    profileVersion += 1
    layoutCount = 0
    screens = []
    glossaryAccess = .ready
    syncingTerms = false
    let version = profileVersion
    revoke()
    terms = []
    lastRules = [:]
    lastAutomatic = []
    suggestions = [:]
    switchProfile()
    readCache([:])
    let before = NSDictionary(dictionary: options)
    loadingProfile = !profile.isEmpty
    guard loadingProfile else { return }
    engine.send("profile", ["profile": profile, "target": target]) { reply in
      guard self.profileVersion == version else { return }
      self.loadingProfile = false
      self.readCache(reply)
      self.layoutCount = reply["layouts"] as? Int ?? 0
      guard self.applyTerms(reply) else {
        self.glossaryAccess = .repair
        self.status = "Cannot read the glossary. You can replace it in Glossary."
        return
      }
      guard !self.optionsLoaded else { return }
      self.optionsLoaded = true
      if before.isEqual(to: self.options),
        let saved = self.drafts[self.profile] ?? (reply["options"] as? Message), !saved.isEmpty
      {
        self.restore(saved)
      }
    }
  }

  @discardableResult
  private func applyTerms(_ reply: Message, afterStop: Bool = false) -> Bool {
    guard let rules = reply["rules"] as? [String: String] else { return false }
    let automatic = Set(reply["automatic"] as? [String] ?? [])
    // A failed start and a normal stop can both return an empty payload.
    // Refresh from disk, but preserve edits until the saved glossary actually changes.
    if afterStop && rules == lastRules && automatic == lastAutomatic { return true }
    glossaryAccess = .ready
    lastRules = rules
    lastAutomatic = automatic
    terms = rules.keys.sorted().map { key in
      let id = terms.first { $0.source == key && $0.target == rules[key] }?.id ?? UUID()
      return Term(id: id, source: key, target: rules[key] ?? "", automatic: automatic.contains(key))
    }
    suggestions = proposals
    return true
  }

  func saveTerms(replace: Bool = false) {
    guard checkCopies(), !editingLocked, !profile.isEmpty else { return }
    guard glossaryAccess == .ready || (replace && !terms.isEmpty) else { return }
    var rules: [String: String] = [:]
    for term in terms {
      guard rules[term.source] == nil else {
        status = "Remove duplicate entries."
        return
      }
      rules[term.source] = term.target
    }
    revoke()
    let savedName =
      mode == "manual" ? profileName.trimmingCharacters(in: .whitespacesAndNewlines) : ""
    status = "Saving glossary…"
    let version = profileVersion
    let automatic = terms.filter { $0.automatic && !$0.edited }.map(\.source)
    let request: Message = [
      "profile": profile, "target": target, "rules": rules, "automatic": automatic,
    ]
    syncingTerms = true
    engine.send("save", request) { reply in
      let success = reply["ok"] as? Bool == true
      if success && !savedName.isEmpty && !self.savedProfiles.contains(savedName) {
        self.savedProfiles.append(savedName)
        UserDefaults.standard.set(self.savedProfiles, forKey: "namedProfiles")
      }
      guard self.profileVersion == version else {
        if !self.syncingTerms && !self.active {
          self.status =
            success ? "The previous glossary was saved." : "Could not save the previous glossary."
        }
        return
      }
      self.syncingTerms = false
      if replace && success {
        self.status = "Glossary saved."
        self.reload()
        return
      }
      self.status =
        success && self.applyTerms(reply)
        ? "Glossary saved." : "Check for empty, duplicate or overly long entries."
    }
  }

  func start() {
    guard checkCopies(), canStart, let game else { return }
    var keys: [Shortcut] = []
    for action in [ShortcutAction.translate, .overlay] {
      guard let key = shortcuts[action].key else { continue }
      let shortcut = Shortcut(key, exclusive: true) { [weak self] in self?.perform(action) }
      guard shortcut.registered else {
        status = "\(key.label) is in use. Choose another combination in Shortcuts."
        return
      }
      keys.append(shortcut)
    }
    sessionKeys = keys
    idleStatus = readPrompt
    suspended = false
    followNow()
    inputCount = inputs() &+ pads.count
    var ai: Message = [
      "translation": translation.json, "analysis": effectiveAnalysis.json, "consent": consent,
    ]
    ai.merge(extras.json) { _, v in v }
    googleUsage = ""
    if translation.provider == "google" { ai["googleLimit"] = googleLimit }
    ai["layout"] = effectiveReader.json
    ai["deep"] = deepActive
    ai["imageConsent"] = imageConsent
    lastOutcome = ""
    nextRead = Date.distantPast
    picture = nil
    layoutState = ""
    let payload: Message = [
      "profile": profile, "offline": offline, "target": target,
      "options": options, "model": managed.isEmpty ? "hy-mt3" : managed, "ai": ai,
    ]
    revoke()
    generation += 1
    let version = generation
    sessionWindow = game
    deadline = Date().addingTimeInterval(Double(delay))
    active = true
    status = "Starting…"
    if accurateOCR { prepareReader() }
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

  /// The first accurate scan on a Mac can take many seconds. Spend them while the model loads.
  private func prepareReader() {
    guard !warmed, scanVersion == nil else { return }
    warmed = true
    scanVersion = generation
    let warm = self.warm
    Task {
      await Task.detached(priority: .userInitiated) { warm() }.value
      scanVersion = nil
      if status == Self.preparing { status = manual || onInput ? readPrompt : "" }
      idleStatus = readPrompt
    }
  }
  private static let preparing = "Preparing accurate OCR…"

  private func reset() {
    picture = nil
    timer?.invalidate()
    timer = nil
    sessionKeys = []
    suspended = false
    looks = 0
    layoutScreen = ""
    generation += 1
    pending = false
    active = false
    outcomeIsCurrent = false
    paused = true
    ready = false
    sessionWindow = nil
    lastOutcome = ""
    pageOverlay.hide()
    revoke()
  }
  func stop(_ message: String = "Translation stopped.") {
    let refresh = active && !profile.isEmpty
    reset()
    status = message
    let version = profileVersion
    let run = generation
    syncingTerms = refresh
    engine.send("stop") { [weak self] reply in
      guard let self, self.profileVersion == version, self.generation == run else { return }
      let updated = self.applyTerms(reply, afterStop: true)
      if !refresh {
        self.syncingTerms = false
        return
      }
      // Refresh the counters even if stop already returned the latest glossary.
      self.engine.send("profile", ["profile": self.profile, "target": self.target]) { saved in
        guard self.profileVersion == version, self.generation == run else { return }
        self.syncingTerms = false
        self.readCache(saved)
        self.layoutCount = saved["layouts"] as? Int ?? 0
        if !updated && !self.applyTerms(saved, afterStop: true) {
          self.glossaryAccess = .stale
          self.status = "Cannot read the glossary. Select the profile again."
        }
      }
    }
    layoutState = ""
  }

  private func current() -> (GameWindow, Bool)? {
    sessionWindow.flatMap(locate)
  }
  private static func find(_ sessionWindow: GameWindow) -> (GameWindow, Bool)? {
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

  private static let emptyReading = "No text detected. Check the selected area."

  private func record(_ diag: Message, interrupted: Bool = false) {
    guard let raw = diag["raw"] as? Int, let kept = diag["kept"] as? Int,
      let shown = diag["shown"] as? Int, raw >= 0, kept >= shown, shown >= 0
    else { return }
    switch diag["phase"] as? String {
    case "empty": lastOutcome = Self.emptyReading
    case "filtered":
      let count = raw == 1 ? "1 line detected" : "\(raw) lines detected"
      lastOutcome = count + " · No translatable text."
    case "stabilizing":
      lastOutcome =
        interrupted ? "Text was still changing when reading paused." : "Waiting for stable text."
    case "translating":
      lastOutcome = interrupted ? "Reading paused while translating." : "Translating…"
    case "ready": lastOutcome = "Translated blocks · \(shown) of \(kept)"
    case "retry":
      lastOutcome = interrupted ? "Reading paused before retry." : "Waiting to retry."
    case "failed": lastOutcome = "Translation failed. Check the service and model."
    default: break
    }
  }

  private func handle(_ reply: Message, fed: Bool = false) {
    guard reply["ok"] as? Bool == true, reply["active"] as? Bool == true else {
      catalog()
      stop(reply["message"] as? String ?? "Service stopped.")
      return
    }
    if let usage = reply["googleUsage"] as? Message, let count = usage["characters"] as? Int {
      let cap = googleLimit == 0 ? "" : " / " + googleLimit.formatted()
      let blocked = usage["blocked"] as? Bool == true ? " · Request blocked by limit" : ""
      googleUsage = "Google · " + count.formatted() + cap + " characters this session" + blocked
    }
    if reply["unchanged"] as? Bool == true {
      if onInput {
        // The page was only checked. Its translation stays in view.
        if fed && changedSinceInput { looks = 0 }
        return
      }
      idleStatus = readPrompt
      pause()
      return
    }
    if fed { changedSinceInput = true }
    if fed && onInput && looked < Self.mostLooks { looks = max(looks, 2) }
    if let layout = reply["layout"] as? Message {
      layoutState = layout["state"] as? String ?? ""
      layoutCount = layout["count"] as? Int ?? 0
      layoutScreen = layout["screen"] as? String ?? ""
    }
    if reply["picture"] as? Bool == true { teach() }
    if let picks = reply["suggestions"] as? [String: String] { suggestions = picks }
    ready = reply["loading"] as? Bool != true
    let message = reply["message"] as? String ?? ""
    let blocks = reply["blocks"] as? [Message] ?? []
    if let diag = reply["diag"] as? Message {
      record(diag)
      if (manual || onInput) && !paused && blocks.isEmpty && diag["kept"] as? Int == 0 {
        status = message.isEmpty ? readPrompt : message
        endReading()
        return
      }
    }
    if !message.isEmpty {
      if ready { showNotice(message) } else { status = message }
    } else if manual {
      if paused {
        status = readPrompt
      } else {
        status =
          blocks.isEmpty
          ? "Scan requested…" : "Press \(readLabel) to hide this, or to translate new text."
      }
    } else if onInput {
      status = Self.waitingForInput
    } else {
      status = "Reading the selected window."
    }
    guard let (window, focused) = current(), focused, !paused else {
      pageOverlay.hide()
      return
    }
    pageOverlay.show(blocks, panels: reply["panels"] as? [Message] ?? [], on: window.frame)
  }
  private static let waitingForInput = "Reading after each key, click or controller button."

  /// Sends the page being translated, once, so the engine can learn its layout meanwhile.
  private func teach() {
    guard let image = picture else { return }
    picture = nil
    let version = generation
    Task {
      let png = await Task.detached(priority: .userInitiated) { WindowOCR.png(image) }.value
      guard generation == version, active, !paused, let png, png.utf8.count <= 5 * 1024 * 1024
      else { return }
      engine.send("picture", ["image": png])
    }
  }

  private func request(_ command: String, _ data: Message = [:]) {
    let version = generation
    pending = true
    engine.send(command, data) { reply in
      guard self.generation == version else { return }
      self.pending = false
      self.handle(reply, fed: command == "feed")
    }
  }

  private var readPrompt: String {
    manual ? "Press \(readLabel) to translate the window." : Self.waitingForInput
  }

  /// Hides the translation and drops the reading in progress.
  private func pause(_ command: String = "pause") {
    let updateOutcome = outcomeIsCurrent
    outcomeIsCurrent = false
    pageOverlay.hide()
    paused = true
    generation += 1
    pending = false
    let version = generation
    engine.send(command) { [weak self] reply in
      guard let self, updateOutcome, generation == version, active, paused,
        let diag = reply["diag"] as? Message
      else { return }
      record(diag, interrupted: true)
    }
  }

  /// Asks for a reading without waiting for the next input.
  func translateNow() {
    if manual {
      toggleReading()
    } else if active, ready, !suspended {
      followNow()
    }
  }

  private func followNow() {
    lastInput = .distantPast
    nextRead = .distantPast
    looks = Self.delays.count
    looked = 0
    changedSinceInput = false
  }

  /// Turns the reading and the translations off without closing the session, or on again.
  func toggleOverlay() {
    guard active else { return }
    suspended.toggle()
    if suspended {
      pause("suspend")
      status = suspendedStatus
      return
    }
    idleStatus = readPrompt
    status = readPrompt
    followNow()
  }
  private var suspendedStatus: String {
    let key = label(.overlay)
    return "Reading is off." + (key.isEmpty ? "" : " Press \(key) to turn it on.")
  }

  /// A page can take a while to appear after a press, and its text can be written one letter at a
  /// time. So one press leads to a few readings, until two of them agree.
  private static let delays = [0.35, 0.4, 0.7, 1.1]
  private static let mostLooks = 10
  /// Inputs that go on for this long are an action, not the choice of a line.
  private static let action = 1.2

  private func follow(_ window: GameWindow) {
    let now = Date()
    let count = inputs() &+ pads.count
    if count != inputCount {
      inputCount = count
      if now.timeIntervalSince(lastInput) > 0.6 { inputsSince = now }
      followNow()
      lastInput = now
      nextRead = now.addingTimeInterval(Self.delays[0])
      if !paused && now.timeIntervalSince(inputsSince) > Self.action { pause() }
    }
    guard scanVersion == nil else {
      if paused { status = Self.preparing }
      return
    }
    if looks > 0 && now >= nextRead {
      let again = !paused && outcomeIsCurrent
      if again {
        generation += 1
        pending = false
      }
      paused = false
      looked += 1
      looks -= 1
      read(window, again: again)
      nextRead = now.addingTimeInterval(Self.delays[min(looked, Self.delays.count - 1)])
      return
    }
    if paused {
      status = idleStatus
    } else if outcomeIsCurrent && !pending {
      request("status")
    }
  }

  /// In manual mode a press asks for one reading. With a translation in view the next press reads
  /// again: new text replaces it, and the same page only hides it.
  private func toggleReading() {
    guard active, ready, !suspended, deadline <= Date() else { return }
    let again = !paused && outcomeIsCurrent && scanVersion == nil && pageOverlay.visible
    guard paused || again else {
      idleStatus = readPrompt
      pause()
      return
    }
    guard let (window, focused) = current(), focused else { return }
    guard scanVersion == nil else {
      idleStatus = "Finishing the previous scan. Press \(readLabel) again."
      return
    }
    idleStatus = readPrompt
    if again {
      // Replies about the old page must not count for the new reading.
      generation += 1
      pending = false
    } else {
      paused = false
      status = "Recognizing text…"
    }
    read(window, again: again)
  }

  private func tick() {
    guard active else { return }
    guard let (window, focused) = current() else {
      stop("Window closed or hidden.")
      return
    }
    if !ready {
      if !pending { request("status") }
      return
    }
    if suspended {
      status = suspendedStatus
      return
    }
    if deadline > Date() {
      status = "Waiting before reading the window…"
      return
    }
    guard focused else {
      if !paused { pause() }
      if onInput { followNow() }
      if !keepNoticeOnPause {
        status = "Paused. Bring the selected window to the front."
      }
      return
    }
    if onInput {
      follow(window)
      return
    }
    if manual && paused {
      status = scanVersion == generation ? Self.preparing : idleStatus
      return
    }
    if let scanVersion {
      if scanVersion != generation {
        status = "Waiting for the previous scan to finish…"
      } else if paused {
        status = Self.preparing
      }
      return
    }
    guard !pending else { return }
    paused = false
    if manual || Date() < nextRead {
      if outcomeIsCurrent {
        request("status")
      } else {
        status = "Waiting for the next scan…"
      }
      return
    }
    read(window)
  }

  private func read(_ window: GameWindow, again: Bool = false) {
    let timing = extras.timing["ocr"] ?? [250, 4]
    nextRead = Date().addingTimeInterval(Double(timing[0]) / 1000)
    let snapshot = manual || onInput
    let version = generation
    let region = band
    let crop = area
    // A single reading cannot wait for the engine to ask for the picture of a new layout.
    let withPicture = deepActive
    scanVersion = version
    let scan = self.scan
    let accurate = accurateOCR
    // Vision should favour the spelling on screen, never the translated names.
    let vocabulary = terms.map(\.source).filter { !$0.isEmpty }
    // Vision may finish long after cancel(). Invalidate the result at the deadline,
    // keeping the single scan slot occupied until the request actually returns.
    let watchdog = Task {
      try await Task.sleep(for: .seconds(timing[1]))
      if !Task.isCancelled, scanVersion == version, generation == version {
        expired(after: timing[1])
      }
    }
    Task {
      let result = await Task.detached(priority: .userInitiated) {
        scan(window, region, withPicture, timing[1], crop, accurate, vocabulary)
      }.value
      watchdog.cancel()
      scanVersion = nil
      guard version == generation, active, !paused else { return }
      guard current()?.1 == true else {
        pause()
        return
      }
      guard let result else {
        stop("Could not read the window. Check Screen Recording permission.")
        return
      }
      if result.timedOut {
        expired(after: timing[1])
        return
      }
      if again && result.lines.isEmpty {
        changedSinceInput = true
        idleStatus = readPrompt
        pause()
        return
      }
      if snapshot && result.lines.isEmpty {
        lastOutcome = Self.emptyReading
        status = manual ? "Press \(readLabel) to try again." : readPrompt
        endReading()
        return
      }
      var payload: Message = ["blocks": result.lines, "area": crop.fractions]
      picture = result.picture
      if snapshot { payload["snapshot"] = true }
      if again { payload["again"] = true }
      if onInput { payload["exact"] = true }
      outcomeIsCurrent = true
      request("feed", payload)
    }
  }

  private func expired(after seconds: Int) {
    lastOutcome = "Text recognition timed out (\(seconds) s)."
    if accurateOCR { lastOutcome += " Turn off accurate OCR and reopen Ludoglot." }
    status =
      manual || onInput
      ? readPrompt : (accurateOCR ? "Accurate OCR timed out." : "Slow OCR. Increase the timeout.")
    outcomeIsCurrent = false
    if manual || onInput {
      endReading()
    } else {
      // Only this scan expired. Keep work on the previous page alive.
      generation += 1
      pageOverlay.hide()
    }
  }

  /// Without a result, manual mode waits for a new press and keeps the reason in view.
  private func endReading() {
    idleStatus = status
    outcomeIsCurrent = false
    pause()
  }
}

@main struct Ludoglot: App {
  @StateObject private var state = MacState()
  @State private var opened = false
  private let version =
    Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""

  private func open() {
    if state.checkCopies() && !opened {
      opened = true
      state.open()
    }
    NSApp.activate(ignoringOtherApps: true)
  }

  var body: some Scene {
    Window("Ludoglot \(version)", id: "main") {
      ZStack {
        if opened {
          SettingsView(state: state)
            .disabled(state.otherCopy)
            .opacity(state.otherCopy ? 0 : 1)
            .accessibilityHidden(state.otherCopy)
        }
        if state.otherCopy {
          VStack(spacing: 16) {
            Label("Another copy is open", systemImage: "macwindow.on.rectangle").font(.title2)
            Text("Quit TranslateGame or Ludoglot and try again.")
            Button("Retry", action: open).keyboardShortcut(.defaultAction)
          }.frame(minWidth: 450, minHeight: 240)
        }
      }
      .environment(\.locale, Locale(identifier: "en"))
      .onAppear(perform: open)
      .onReceive(NSWorkspace.shared.publisher(for: \.runningApplications)) { _ in
        if opened && !state.otherCopy { state.checkCopies() }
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
    MenuBarExtra(
      "Ludoglot",
      systemImage: state.suspended ? "captions.bubble" : "captions.bubble.fill",
      isInserted: Binding(get: { state.active }, set: { _ in })
    ) {
      Button(state.suspended ? "Turn reading on" : "Turn reading off") { state.toggleOverlay() }
      if state.manual || state.onInput {
        Button("Translate now") { state.translateNow() }.disabled(state.suspended)
      }
      Divider()
      Button("Stop") { state.stop() }
    }
  }
}
