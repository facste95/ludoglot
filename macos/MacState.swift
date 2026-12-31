import Combine
import SwiftUI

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
  @Published var sources = ["en": "English"]
  /// The language of the game. Choosing the same one twice swaps the two.
  @Published var source = "en" {
    didSet {
      guard oldValue != source else { return }
      if source == target { target = oldValue }
      reload()
      if accurate { prepareReader() }
    }
  }
  @Published var target = "it" {
    didSet {
      guard oldValue != target else { return }
      if source == target {
        guard sources[oldValue] != nil else {
          status = "This Mac cannot read \(languages[oldValue] ?? oldValue) in a game."
          target = oldValue
          return
        }
        source = oldValue
      }
      reload()
    }
  }
  /// English is the only language with a choice.
  var accurate: Bool { accurateOCR || source != WindowOCR.fast }
  var languageName: String { sources[source] ?? source }
  @Published var mode = "none" { didSet { reload() } }
  @Published private(set) var cacheLimit = 0
  @Published private(set) var cacheCount = 0
  @Published private(set) var changingCache = false
  /// The checks replace it, so that they never touch the choices of who uses this Mac.
  static var defaults = UserDefaults.standard
  @Published var savedProfiles = defaults.stringArray(forKey: "namedProfiles") ?? []
  @Published var profileName = "" { didSet { reload() } }
  @Published var area = Selection.unit { didSet { revoke() } }
  @Published var band = "whole" { didSet { revoke() } }
  @Published var delay = 5 { didSet { revoke() } }
  @Published var accurateOCR = false {
    didSet {
      revoke()
      if accurateOCR { prepareReader() }
    }
  }
  @Published var manual = false { didSet { revoke() } }
  /// Reads after each key, click or controller button instead of at regular intervals.
  @Published var onInput = false { didSet { revoke() } }
  @Published private(set) var shortcuts = Shortcuts.standard
  @Published private(set) var controllers: [String] = []
  /// Off for a while: no reading and no translation in view, with the session still open.
  @Published private(set) var suspended = false
  /// The user took this page away. The session goes on, and new text is shown again.
  @Published private(set) var hidden = false
  @Published var offline = false
  @Published var googleLimit = 10000 { didSet { revoke() } }
  @Published private(set) var googleUsage = ""
  @Published var consent = false
  let accounts = Accounts()
  @Published private var translator = MacChoice(provider: "local", model: "hy-mt3")
  @Published private var analyst = MacChoice(provider: "off")
  @Published var extras = Extras() { didSet { revoke() } }
  @Published var suggestions: [String: String] = [:]
  @Published var linked = false { didSet { revoke() } }
  var canLink: Bool { !translation.google && (translation.remote || translation.model == "gemma4-e2b") }
  var effectiveAnalysis: MacChoice { linked ? MacChoice(provider: "joint") : analysis }
  var canJoin: Bool { !translation.google && (translation.remote || translation.model != "hy-mt3") }
  var required: Set<String> {
    Set([translation, effectiveAnalysis].filter { $0.provider == "local" }.map { $0.model })
  }
  /// The last choice of each service, so that trying another one loses nothing.
  private var tried: [String: MacChoice] = [:]
  /// Keys and addresses live in the accounts. A choice only borrows them.
  private func filled(_ choice: MacChoice) -> MacChoice {
    var choice = choice
    choice.token = accounts[choice.provider].token
    choice.base = accounts[choice.provider].base
    return choice
  }
  private func replaced(_ old: MacChoice, by new: MacChoice, _ role: String, local: String) -> MacChoice {
    var choice = new
    if new.provider != old.provider { tried[role + old.provider] = old }
    choice.changed(from: old, local: local, last: tried[role + new.provider])
    if Accounts.services.contains(choice.provider) { accounts.open() }
    return choice
  }
  var translation: MacChoice {
    get { filled(translator) }
    set {
      let choice = replaced(translator, by: newValue, "translation ", local: "hy-mt3")
      if translator.remote != choice.remote {
        extras.changeProvider(fromRemote: translator.remote, preset: activePreset)
      }
      translator = choice
      if !canLink { linked = false }
      revoke()
    }
  }
  var analysis: MacChoice {
    get { filled(analyst) }
    set {
      analyst = replaced(analyst, by: newValue, "analysis ", local: "qwen3")
      revoke()
    }
  }
  @Published var terms: [Term] = [] { didSet { if !active && !readingTerms { revoke() } } }
  /// The glossary comes from the engine, so the user changed nothing that they had confirmed.
  private var readingTerms = false
  @Published var models: [MacModel] = []
  @Published var active = false
  @Published var busy = false
  @Published var progress = 0.0
  private var keepNoticeOnPause = false
  @Published private var message = "Choose a window to get started."
  /// Set at every tick of a session, so it redraws the settings only when the words change.
  var status: String {
    get { message }
    set {
      keepNoticeOnPause = false
      update(\.message, newValue)
    }
  }
  /// Publishing a value redraws the whole window, even when the value is the same.
  private func update<T: Equatable>(_ path: ReferenceWritableKeyPath<MacState, T>, _ value: T) {
    if self[keyPath: path] != value { self[keyPath: path] = value }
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
  let activity = ActivityLog()
  let statusBadge = StatusBadge()
  /// The symbol over the game. Like the list below, it is a choice for the whole app.
  @Published var showStatus = defaults.object(forKey: "showStatus") as? Bool ?? true {
    didSet {
      Self.defaults.set(showStatus, forKey: "showStatus")
      if !showStatus { statusBadge.hide() }
    }
  }
  @Published var showActivity = defaults.bool(forKey: "showActivity") {
    didSet { Self.defaults.set(showActivity, forKey: "showActivity") }
  }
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
  /// The accurate recognizer is loading. A scan would only wait for it.
  private var warming = false
  /// A press that still has to be served. It waits for the model or for Vision, and is never lost.
  private var requested = false
  /// Some blocks of the page in view are still being translated.
  private var working = false
  /// The translation is ready and the context model is checking its dialogue.
  private var checking = false
  private var reviewed = (total: 0, wrong: 0)
  private var seen: (window: GameWindow, focused: Bool)?
  private var busySince: Date?
  private var greeted = false
  private var missing = 0
  private var began = Date()
  private var told = ""
  // A local failure or pause can leave the engine with the previous page's counters.
  private var outcomeIsCurrent = false
  private var pending = false
  private var paused = true
  private var ready = false
  private var deadline = Date()
  private var sessionWindow: GameWindow?
  private var watching: AnyCancellable?
  init(engine: Engine? = nil) {
    self.engine = engine ?? Engine()
    watching = accounts.objectWillChange.sink { [weak self] in self?.objectWillChange.send() }
    accounts.changed = { [weak self] service in
      guard let self else { return }
      if translator.provider == service { translator.models = [] }
      if analyst.provider == service { analyst.models = [] }
      revoke()
    }
  }

  var game: GameWindow? { windows.first { $0.id == selected } }
  var profile: String {
    if mode == "auto" { return game?.automatic ?? "" }
    return mode == "manual" && !typedName.isEmpty ? "manual:" + typedName : ""
  }
  private var typedName: String { profileName.trimmingCharacters(in: .whitespacesAndNewlines) }
  private func remember(_ name: String) {
    guard !name.isEmpty, !savedProfiles.contains(name) else { return }
    savedProfiles.append(name)
    Self.defaults.set(savedProfiles, forKey: "namedProfiles")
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
    if let accountIssue { return accountIssue }
    if !translation.valid || !effectiveAnalysis.valid || (linked && !canLink) {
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
  private var accountIssue: String? {
    let online = [translation, effectiveAnalysis].filter { Accounts.services.contains($0.provider) }
    guard !online.isEmpty else { return nil }
    switch accounts.access {
    case .unread, .reading: return "Reading the saved keys…"
    case .denied: return "Allow the use of the saved keys in Accounts."
    case .ready: return online.compactMap(\.missing).first.map { "Add the \($0) in Accounts." }
    }
  }
  /// What is still missing before a session can start.
  var startIssue: String? {
    if !permission { return "Allow Screen Recording to start." }
    if game == nil { return "Choose a window to get started." }
    if busy { return "Wait for the download to finish." }
    if listing { return "Wait for the model list." }
    if changingCache || loadingProfile || syncingTerms {
      return "The profile is still being saved. Try again in a moment."
    }
    if let configurationIssue { return configurationIssue }
    if !offline { return "Select Allow reading to start." }
    if needsConsent && !consent { return "Allow the text to be sent to start." }
    return nil
  }
  var canStart: Bool { !active && startIssue == nil }
  /// The confirmations stay valid until Ludoglot quits, or until one of the choices they cover
  /// changes. Otherwise the shortcut could start only one session.
  private func revoke() {
    offline = false
    consent = false
  }
  private var warmed: Set<String> = []
  var warm: (String) -> Void = WindowOCR.warm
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

  private func restore(_ data: Message) {
    func choice(_ name: String, _ fallback: MacChoice) -> MacChoice {
      guard let c = data[name] as? [String: String], let provider = c["provider"] else {
        return fallback
      }
      var v = MacChoice(provider: provider)
      v.changed(from: MacChoice(provider: ""), local: "")
      let old = ["translation": translator, "analysis": analyst][name]
      if let old, old.provider == provider { v = old }
      v.model = c["model"] ?? ""
      v.effort = c["effort"] ?? ""
      return v
    }
    googleLimit = data["googleLimit"] as? Int ?? 10000
    translator = choice("translation", MacChoice(provider: "local", model: "hy-mt3"))
    analyst = choice("analysis", MacChoice(provider: "off"))
    if [translator, analyst].contains(where: { Accounts.services.contains($0.provider) }) {
      accounts.open()
    }
    extras = Extras()
    extras.restore(data)
    linked = data["linked"] as? Bool == true && canLink
    let reading = data["reading"] as? Message ?? [:]
    manual = reading["manual"] as? Bool ?? manual
    onInput = !manual && reading["input"] as? Bool ?? (onInput && !manual)
    accurateOCR = reading["accurate"] as? Bool ?? accurateOCR
    // Up to 0.8.0 a profile did not say its language, because it was always English.
    let from = reading["source"] as? String ?? "en"
    var to = reading["target"] as? String ?? target
    if from == to { to = from == "it" ? "en" : "it" }
    if sources[from] != nil, languages[to] != nil {
      // In this order the two are never the same.
      if from == target { (target, source) = (to, from) } else { (source, target) = (from, to) }
    }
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
      self.revoke()
      self.status = "Engine unavailable. Reopen Ludoglot."
      self.activity.add(self.status, problem: true)
    }
    do { try engine.launch() } catch {
      engine.failure?()
      return
    }
    shortcuts = Shortcuts(saved: Self.defaults.dictionary(forKey: "shortcuts"))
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
      let place = current()
      stop()
      if showStatus, let (window, focused) = place, focused {
        statusBadge.show(.note(status, problem: false), on: window.frame)
      }
      return
    }
    guard !startingSoon else { return }
    startingSoon = true
    Task {
      // The end of the previous session still updates the profile for a moment.
      for _ in 0..<50 where syncingTerms || loadingProfile || accounts.access == .reading {
        try? await Task.sleep(for: .seconds(0.1))
      }
      startingSoon = false
      guard !active else { return }
      start()
      if !active {
        NSApp.activate(ignoringOtherApps: true)
        NSApp.windows.first(where: { $0.canBecomeMain })?.makeKeyAndOrderFront(nil)
      }
    }
  }
  private var startingSoon = false

  private func registerSession() {
    hotkey = nil
    hotkey = shortcuts[.session].key.map { Shortcut($0) { [weak self] in self?.toggleSession() } }
    sessionShortcut = hotkey?.registered == true
  }

  private func perform(_ action: ShortcutAction) {
    switch action {
    case .session: toggleSession()
    case .translate: translateNow()
    case .hide: hideTranslations()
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
    Self.defaults.set(shortcuts.saved, forKey: "shortcuts")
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
      guard let self, let items = reply["models"] as? [Message] else { return }
      let names = [
        "qwen3-1.7b": "Qwen3 1.7B", "qwen3-4b": "Qwen3 4B",
        "hy-mt3": "Hy-MT3 1.8B", "qwen3": "Qwen3 0.6B", "gemma4-e2b": "Gemma 4 E2B",
      ]
      self.models = items.compactMap { row in
        guard let id = row["id"] as? String, let size = row["size"] as? Int else { return nil }
        return MacModel(
          id: id, name: names[id] ?? id, size: size, installed: row["installed"] as? Bool == true,
          present: row["present"] as? Bool == true)
      }
      self.languages = reply["names"] as? [String: String] ?? self.languages
      let sources = reply["sources"] as? [String: String] ?? [:]
      self.sources.merge(sources.filter { WindowOCR.reads($0.key) }) { $1 }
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
  enum Role { case translation, analysis }
  static let choices: [Role: ReferenceWritableKeyPath<MacState, MacChoice>] = [
    .translation: \.translation, .analysis: \.analysis,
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
    for (name, value) in [("translation", translator), ("analysis", analyst)] {
      data[name] = ["provider": value.provider, "model": value.model, "effort": value.effort]
    }
    data["googleLimit"] = googleLimit
    data["linked"] = linked
    var reading: Message = ["manual": manual, "accurate": accurateOCR, "input": onInput]
    if band == "custom" { reading["area"] = area.fractions }
    (reading["source"], reading["target"]) = (source, target)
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
    engine.send("profile", ["profile": profile, "source": source, "target": target]) { reply in
      guard self.profileVersion == version else { return }
      self.loadingProfile = false
      self.readCache(reply)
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
    readingTerms = true
    defer { readingTerms = false }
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
    let savedName = mode == "manual" ? typedName : ""
    status = "Saving glossary…"
    let version = profileVersion
    let automatic = terms.filter { $0.automatic && !$0.edited }.map(\.source)
    let request: Message = [
      "profile": profile, "source": source, "target": target, "rules": rules,
      "automatic": automatic,
    ]
    syncingTerms = true
    engine.send("save", request) { reply in
      let success = reply["ok"] as? Bool == true
      if success { self.remember(savedName) }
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
    guard checkCopies(), !active else { return }
    if let startIssue {
      status = startIssue
      activity.add("Not started. " + startIssue, problem: true)
      return
    }
    guard let game else { return }
    var keys: [Shortcut] = []
    for action in [ShortcutAction.translate, .hide, .overlay] {
      guard let key = shortcuts[action].key else { continue }
      let shortcut = Shortcut(key, exclusive: true) { [weak self] in self?.perform(action) }
      guard shortcut.registered else {
        status = "\(key.label) is in use. Choose another combination in Shortcuts."
        activity.add("Not started. " + status, problem: true)
        return
      }
      keys.append(shortcut)
    }
    sessionKeys = keys
    idleStatus = readPrompt
    suspended = false
    hidden = false
    followNow()
    inputCount = inputs() &+ pads.count
    var ai: Message = [
      "translation": translation.json, "analysis": effectiveAnalysis.json, "consent": consent,
    ]
    ai.merge(extras.json) { _, v in v }
    googleUsage = ""
    if translation.provider == "google" { ai["googleLimit"] = googleLimit }
    lastOutcome = ""
    nextRead = Date.distantPast
    let payload: Message = [
      "profile": profile, "offline": offline, "source": source, "target": target,
      "options": options, "model": managed.isEmpty ? "hy-mt3" : managed, "ai": ai,
    ]
    generation += 1
    let version = generation
    sessionWindow = game
    // A manual reading already waits for its own press.
    deadline = Date().addingTimeInterval(manual ? 0 : Double(delay))
    requested = false
    working = false
    checking = false
    reviewed = (0, 0)
    greeted = false
    missing = 0
    busySince = nil
    told = ""
    lastMessage = ""
    began = Date()
    active = true
    status = "Starting…"
    activity.add(
      "Started · \(translation.label) · "
        + (manual ? "Manual" : onInput ? "On input" : "Automatic")
        + (accurate ? " · Accurate OCR" : ""))
    if accurate { prepareReader() }
    engine.send("start", payload) { [self] reply in
      guard self.generation == version else { return }
      self.handle(reply)
      guard self.active else { return }
      if mode == "manual" { remember(typedName) }
      let timer = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in
        Task { @MainActor in
          self?.tick()
          self?.signal()
        }
      }
      self.timer = timer
      RunLoop.main.add(timer, forMode: .common)
    }
  }

  /// The first accurate scan on a Mac can take many seconds. Spend them before the first press.
  private func prepareReader() {
    guard !warming, scanVersion == nil, warmed.insert(source).inserted else { return }
    warming = true
    let warm = self.warm
    let language = source
    let start = Date()
    Task {
      try? await Task.sleep(for: .seconds(25))
      if warming {
        say("Accurate OCR is not ready yet. If this goes on, turn it off in Modes and reopen Ludoglot.",
          problem: true)
      }
    }
    Task {
      await Task.detached(priority: .userInitiated) { warm(language) }.value
      warming = false
      let seconds = Date().timeIntervalSince(start)
      if seconds > 1 { activity.add("Accurate OCR ready in " + Self.seconds(seconds)) }
      if status == Self.preparing { status = manual || onInput ? readPrompt : "" }
    }
  }
  private static func seconds(_ value: TimeInterval) -> String {
    String(format: "%.1f s", locale: Locale(identifier: "en"), value)
  }
  private static let preparing = "Preparing accurate OCR…"

  private func reset() {
    timer?.invalidate()
    timer = nil
    sessionKeys = []
    suspended = false
    hidden = false
    looks = 0
    generation += 1
    pending = false
    active = false
    outcomeIsCurrent = false
    paused = true
    ready = false
    sessionWindow = nil
    lastOutcome = ""
    requested = false
    working = false
    seen = nil
    pageOverlay.hide()
    statusBadge.hide()
  }
  func stop(_ message: String = "Translation stopped.", problem: Bool = false) {
    let refresh = active && !profile.isEmpty
    if active { activity.add(message, problem: problem) }
    let place = problem && showStatus ? current() : nil
    reset()
    // This service asks again in every session.
    if translation.provider == "google-free" { consent = false }
    status = message
    if let (window, focused) = place, focused {
      statusBadge.show(.note(message, problem: true), on: window.frame)
    }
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
      let request = ["profile": self.profile, "source": self.source, "target": self.target]
      self.engine.send("profile", request) { saved in
        guard self.profileVersion == version, self.generation == run else { return }
        self.syncingTerms = false
        self.readCache(saved)
        if !updated && !self.applyTerms(saved, afterStop: true) {
          self.glossaryAccess = .stale
          self.status = "Cannot read the glossary. Select the profile again."
        }
      }
    }
  }

  private func current() -> (GameWindow, Bool)? {
    sessionWindow.flatMap(locate)
  }
  private static func find(_ sessionWindow: GameWindow) -> (GameWindow, Bool)? {
    guard let row = GameWindow.current(sessionWindow) else { return nil }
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
    let outcome: String
    switch diag["phase"] as? String {
    case "empty": outcome = Self.emptyReading
    case "filtered":
      outcome = (raw == 1 ? "1 line detected" : "\(raw) lines detected") + " · No translatable text."
    case "stabilizing":
      outcome =
        interrupted ? "Text was still changing when reading paused." : "Waiting for stable text."
    case "translating":
      outcome = interrupted ? "Reading paused while translating." : "Translating…"
    case "ready": outcome = "Translated blocks · \(shown) of \(kept)"
    case "retry":
      outcome = interrupted ? "Reading paused before retry." : "Waiting to retry."
    case "failed": outcome = "Translation failed. Check the service and model."
    default: return
    }
    update(\.lastOutcome, outcome)
    if !interrupted { report(outcome, phase: diag["phase"] as? String ?? "", done: shown == kept, shown) }
  }

  /// Writes the end of a reading in the activity, once.
  private func report(_ outcome: String, phase: String, done: Bool, _ shown: Int) {
    if phase == "translating" { told = "" }
    guard phase != "stabilizing", phase != "translating", phase != "ready" || done,
      told != outcome
    else { return }
    told = outcome
    if phase == "ready" {
      activity.add(
        (shown == 1 ? "1 block translated" : "\(shown) blocks translated")
          + (manual ? " in " + Self.seconds(Date().timeIntervalSince(began)) : ""))
      if manual || statusBadge.busy { badge(.done) }
    } else if manual {
      say(outcome, problem: true)
    } else {
      activity.add(outcome, problem: phase == "failed")
    }
  }

  /// Writes in the activity how many lines the context model has checked and corrected.
  private func checked(_ review: Message?) {
    let total = review?["checked"] as? Int ?? 0, wrong = review?["corrected"] as? Int ?? 0
    guard total != reviewed.total else { return }
    if total > reviewed.total {
      let (lines, corrected) = (total - reviewed.total, wrong - reviewed.wrong)
      activity.add(
        "Dialogue checked · " + (corrected == 0 ? "nothing to correct" : "\(corrected) of \(lines) corrected"))
      if manual { badge(.done) }
    }
    reviewed = (total, wrong)
  }

  private func badge(_ content: StatusBadge.Content) {
    guard showStatus, let seen, seen.focused || content != .done else { return }
    statusBadge.show(content, on: seen.window.frame)
  }
  /// Tells the user something both in the activity and over the game.
  private func say(_ text: String, problem: Bool = false) {
    activity.add(text, problem: problem)
    badge(.note(text, problem: problem))
  }

  /// What a new reading must wait for.
  private var waitingFor: String? {
    if !ready { return "Loading the model…" }
    if warming { return Self.preparing }
    return scanVersion == nil ? nil : "Finishing the previous scan…"
  }

  /// Keeps the symbol over the game while there is something to wait for.
  private func signal() {
    guard active, !suspended, let seen, seen.focused else {
      busySince = nil
      if statusBadge.busy { statusBadge.hide() }
      return
    }
    let reading = !paused && (working || checking || (manual && scanVersion == generation))
    guard !ready || warming || requested || reading else {
      busySince = nil
      if statusBadge.busy { statusBadge.hide() }
      if !greeted && deadline <= Date() {
        greeted = true
        if statusBadge.content == nil {
          badge(.note(manual ? readPrompt : "Translating this window", problem: false))
        }
      }
      return
    }
    let since = busySince ?? Date()
    busySince = since
    // Without a press, a quick translation needs no announcement.
    if manual || Date().timeIntervalSince(since) > 0.3 {
      badge(.busy(reading ? "" : waitingFor ?? ""))
    }
  }

  private func handle(_ reply: Message, fed: Bool = false) {
    guard reply["ok"] as? Bool == true, reply["active"] as? Bool == true else {
      catalog()
      stop(reply["message"] as? String ?? "Service stopped.", problem: true)
      return
    }
    if let usage = reply["googleUsage"] as? Message, let count = usage["characters"] as? Int {
      let cap = googleLimit == 0 ? "" : " / " + googleLimit.formatted()
      let blocked = usage["blocked"] as? Bool == true ? " · Request blocked by limit" : ""
      update(
        \.googleUsage,
        "Google · " + count.formatted() + cap + " characters this session" + blocked)
    }
    if reply["unchanged"] as? Bool == true {
      if onInput {
        // The page was only checked. Its translation stays in view.
        if fed && reply["doubtful"] as? Bool == true && looked < Self.mostLooks {
          looks = max(looks, 1)  // One word is different: another reading tells if it is noise.
        } else if fed && changedSinceInput {
          looks = 0
        }
        return
      }
      if working {
        activity.add("Same page · Still translating")
        return
      }
      idleStatus = readPrompt
      say("Same page · Translation hidden")
      pause()
      return
    }
    if reply["hidden"] as? Bool == true {
      working = false
      status = hiddenStatus
      return
    }
    update(\.hidden, false)
    if fed {
      changedSinceInput = true
      if manual { told = "" }
    }
    if fed && onInput && looked < Self.mostLooks { looks = max(looks, 2) }
    if let picks = reply["suggestions"] as? [String: String] { update(\.suggestions, picks) }
    let wasReady = ready
    ready = reply["loading"] as? Bool != true
    if ready && !wasReady {
      activity.add("Model ready in " + Self.seconds(Date().timeIntervalSince(began)))
    }
    let message = reply["message"] as? String ?? ""
    let blocks = reply["blocks"] as? [Message] ?? []
    if ready && message != lastMessage {
      lastMessage = message
      if !message.isEmpty { say(message, problem: true) }
    }
    working = false
    checking = false
    if let diag = reply["diag"] as? Message {
      let phase = diag["phase"] as? String
      let partial = diag["shown"] as? Int ?? 0 < diag["kept"] as? Int ?? 0
      working = partial && message.isEmpty && ["translating", "ready"].contains(phase)
      record(diag)
      let review = reply["review"] as? Message
      checking = review?["active"] as? Bool == true
      checked(review)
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
          ? waitingPage : "Press \(readLabel) to hide this, or to translate new text."
      }
    } else if onInput {
      status = Self.waitingForInput
    } else {
      status = "Reading the selected window."
    }
    let place = current()
    guard !paused, place?.1 != false else {
      pageOverlay.hide()
      return
    }
    guard let (window, _) = place else { return }
    pageOverlay.show(blocks, panels: reply["panels"] as? [Message] ?? [], on: window.frame)
  }
  private var lastMessage = ""
  /// A page shows only when all of it is ready, so until then the status says what is missing.
  private var waitingPage: String {
    if checking { return "Checking the dialogue…" }
    return working ? "Translating the page…" : "Scan requested…"
  }
  private static let waitingForInput = "Reading after each key, click or controller button."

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
    working = false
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

  /// The press of the Translate shortcut. Whatever happens, the user is told.
  func translateNow() {
    guard active else { return }
    if suspended {
      say(suspendedStatus)
      return
    }
    seen = current().map { ($0.0, $0.1) }
    guard seen?.focused == true else {
      say("Bring the game to the front, then press \(readLabel) again.", problem: true)
      return
    }
    guard manual else {
      activity.add("\(readLabel) received")
      if hidden {
        hidden = false
        engine.send("show")
      }
      followNow()
      return
    }
    if requested || (!paused && scanVersion == generation) {
      activity.add("\(readLabel) received · " + (requested ? "Already waiting" : "Already reading"))
      return
    }
    requested = true
    activity.add("\(readLabel) received" + (waitingFor.map { " · " + $0 } ?? ""))
    serve()
    signal()
  }

  private func followNow() {
    lastInput = .distantPast
    nextRead = .distantPast
    looks = Self.delays.count
    looked = 0
    changedSinceInput = false
  }

  /// Takes the translations off the screen. In Manual the next press reads again. In the other modes
  /// the same page stays hidden, and new text is translated and shown.
  func hideTranslations() {
    guard active else { return }
    if suspended {
      say(suspendedStatus)
      return
    }
    seen = current().map { ($0.0, $0.1) }
    guard pageOverlay.visible || requested || !paused else {
      say("No translation to hide.")
      return
    }
    requested = false
    hidden = !manual
    pause(manual ? "pause" : "hide")
    looks = 0
    idleStatus = manual ? readPrompt : hiddenStatus
    status = idleStatus
    say("Translations hidden.")
  }
  private var hiddenStatus: String {
    let key = label(.translate)
    return "Translations hidden until new text appears."
      + (key.isEmpty ? "" : " Press \(key) to show them.")
  }

  /// Turns the reading and the translations off without closing the session, or on again.
  func toggleOverlay() {
    guard active else { return }
    suspended.toggle()
    requested = false
    seen = current().map { ($0.0, $0.1) }
    if suspended {
      if hidden { engine.send("show") }
      hidden = false
      pause()
      status = suspendedStatus
      say(suspendedStatus)
      return
    }
    say("Reading is on.")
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
    guard scanVersion == nil, !warming else {
      if paused { status = waitingFor ?? "" }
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

  /// In manual mode a press asks for one reading. With a translation in view it reads again: new
  /// text replaces it, and the same page only hides it.
  private func serve() {
    guard requested, active, !suspended, waitingFor == nil, let seen, seen.focused else { return }
    requested = false
    idleStatus = readPrompt
    began = Date()
    let again = !paused && outcomeIsCurrent
    if again {
      // Replies about the old page must not count for the new reading.
      generation += 1
      pending = false
    } else {
      paused = false
      status = "Recognizing text…"
    }
    read(seen.window, again: again)
  }

  private func tick() {
    guard active else { return }
    guard let (window, focused) = current() else {
      // The list of windows can miss one for a moment. That must not end the session.
      missing += 1
      if missing >= 5 { stop("Window closed or hidden.", problem: true) }
      return
    }
    missing = 0
    seen = (window, focused)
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
    if manual && requested {
      serve()
      if requested { status = waitingFor ?? "" }
      return
    }
    if manual && paused {
      status = warming ? Self.preparing : idleStatus
      return
    }
    if warming {
      status = Self.preparing
      return
    }
    if let scanVersion {
      if scanVersion != generation { status = waitingFor ?? "" }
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
    scanVersion = version
    let scan = self.scan
    let accurate = self.accurate
    let language = source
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
        scan(window, region, timing[1], crop, accurate, vocabulary, language)
      }.value
      watchdog.cancel()
      scanVersion = nil
      guard version == generation, active, !paused else { return }
      guard current()?.1 != false else {
        pause()
        return
      }
      guard let result else {
        stop("Could not read the window. Check Screen Recording permission.", problem: true)
        return
      }
      if result.timedOut {
        expired(after: timing[1])
        return
      }
      if manual {
        let count = result.lines.count
        activity.add(
          (count == 1 ? "1 line read" : "\(count) lines read") + " in "
            + Self.seconds(Date().timeIntervalSince(began)))
      }
      if again && result.lines.isEmpty {
        if manual { say(Self.emptyReading, problem: true) }
        changedSinceInput = true
        idleStatus = readPrompt
        pause()
        return
      }
      if snapshot && result.lines.isEmpty {
        lastOutcome = Self.emptyReading
        if manual { say(Self.emptyReading, problem: true) }
        status = manual ? "Press \(readLabel) to try again." : readPrompt
        endReading()
        return
      }
      var payload: Message = ["blocks": result.lines, "area": crop.fractions]
      if snapshot { payload["snapshot"] = true }
      if again { payload["again"] = true }
      if onInput { payload["exact"] = true }
      outcomeIsCurrent = true
      if manual && !again { working = true }
      request("feed", payload)
    }
  }

  private func expired(after seconds: Int) {
    lastOutcome = "Text recognition timed out (\(seconds) s)."
    if accurateOCR { lastOutcome += " Turn off accurate OCR and reopen Ludoglot." }
    say(lastOutcome, problem: true)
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
