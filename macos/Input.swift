import AppKit
import Carbon
import GameController

/// A combination of the keyboard. The numbers are the ones of macOS, so they survive a change of layout.
struct HotKey: Hashable {
  let code: UInt32
  let modifiers: UInt32
  static let standard = UInt32(controlKey | optionKey)
  static let t = HotKey(kVK_ANSI_T), r = HotKey(kVK_ANSI_R), h = HotKey(kVK_ANSI_H)
  static let x = HotKey(kVK_ANSI_X), g = HotKey(kVK_ANSI_G), y = HotKey(kVK_ANSI_Y)

  init(_ code: Int, _ modifiers: UInt32 = standard) {
    self.code = UInt32(code)
    self.modifiers = modifiers
  }

  /// The combination of a key press, if it is safe to take it away from every other app.
  init?(_ event: NSEvent) {
    let flags: [(NSEvent.ModifierFlags, Int)] = [
      (.control, controlKey), (.option, optionKey), (.shift, shiftKey), (.command, cmdKey),
    ]
    let held = flags.reduce(0) { event.modifierFlags.contains($1.0) ? $0 | $1.1 : $0 }
    let code = Int(event.keyCode)
    // Shift alone still types a letter.
    guard held & (controlKey | optionKey | cmdKey) != 0 || Self.special[code]?.first == "F"
    else { return nil }
    self.init(code, UInt32(held))
  }

  var saved: String { "\(modifiers):\(code)" }
  init?(saved: String) {
    let parts = saved.split(separator: ":").compactMap { UInt32($0) }
    guard parts.count == 2, parts[1] < 128, parts[0] < 0x10000 else { return nil }
    self.init(Int(parts[1]), parts[0])
  }

  /// Different for each combination, so that a press reaches only its own action.
  var id: UInt32 { modifiers << 8 | code }

  var label: String {
    [(controlKey, "⌃"), (optionKey, "⌥"), (shiftKey, "⇧"), (cmdKey, "⌘")]
      .reduce("") { modifiers & UInt32($1.0) != 0 ? $0 + $1.1 : $0 } + name
  }

  private static let special: [Int: String] = [
    kVK_F1: "F1", kVK_F2: "F2", kVK_F3: "F3", kVK_F4: "F4", kVK_F5: "F5", kVK_F6: "F6",
    kVK_F7: "F7", kVK_F8: "F8", kVK_F9: "F9", kVK_F10: "F10", kVK_F11: "F11", kVK_F12: "F12",
    kVK_F13: "F13", kVK_F14: "F14", kVK_F15: "F15", kVK_F16: "F16", kVK_F17: "F17",
    kVK_F18: "F18", kVK_F19: "F19", kVK_F20: "F20",
    kVK_Space: "Space", kVK_Return: "Return", kVK_Tab: "Tab", kVK_Delete: "Delete",
    kVK_ForwardDelete: "Forward Delete", kVK_Escape: "Esc", kVK_Home: "Home", kVK_End: "End",
    kVK_PageUp: "Page Up", kVK_PageDown: "Page Down", kVK_LeftArrow: "←", kVK_RightArrow: "→",
    kVK_UpArrow: "↑", kVK_DownArrow: "↓",
  ]

  private var name: String {
    if let name = Self.special[Int(code)] { return name }
    guard let source = TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue(),
      let data = TISGetInputSourceProperty(source, kTISPropertyUnicodeKeyLayoutData)
    else { return "Key \(code)" }
    let layout = Unmanaged<CFData>.fromOpaque(data).takeUnretainedValue() as Data
    var dead: UInt32 = 0
    var length = 0
    var characters = [UniChar](repeating: 0, count: 4)
    let status = layout.withUnsafeBytes { bytes in
      UCKeyTranslate(
        bytes.bindMemory(to: UCKeyboardLayout.self).baseAddress, UInt16(code),
        UInt16(kUCKeyActionDisplay), 0, UInt32(LMGetKbdType()),
        OptionBits(kUCKeyTranslateNoDeadKeysMask), &dead, characters.count, &length, &characters)
    }
    let text = String(utf16CodeUnits: characters, count: length)
      .trimmingCharacters(in: .whitespacesAndNewlines)
    return status == noErr && !text.isEmpty ? text.uppercased() : "Key \(code)"
  }

  /// Registering a combination does not fail when macOS itself already uses it.
  var usedBySystem: Bool {
    var list: Unmanaged<CFArray>?
    guard CopySymbolicHotKeys(&list) == noErr,
      let rows = list?.takeRetainedValue() as? [[String: Any]]
    else { return false }
    return rows.contains {
      $0[kHISymbolicHotKeyEnabled] as? Bool == true
        && $0[kHISymbolicHotKeyCode] as? UInt32 == code
        && $0[kHISymbolicHotKeyModifiers] as? UInt32 == modifiers
    }
  }
}

final class Shortcut {
  static let signature: OSType = 0x5447_4D43
  private let key: HotKey
  private var reference: EventHotKeyRef?
  private var handler: EventHandlerRef?
  private let action: () -> Void
  var registered: Bool { reference != nil }
  /// An exclusive shortcut is refused when macOS or another exclusive shortcut has the combination.
  /// No public API reveals the apps that share it without exclusivity.
  init(_ key: HotKey, exclusive: Bool = false, _ action: @escaping () -> Void) {
    self.key = key
    self.action = action
    if exclusive && key.usedBySystem { return }
    var type = EventTypeSpec(
      eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
    let status = InstallEventHandler(
      GetApplicationEventTarget(),
      { _, event, data in
        guard let data, let event else { return OSStatus(eventNotHandledErr) }
        var pressed = EventHotKeyID()
        GetEventParameter(
          event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
          nil, MemoryLayout<EventHotKeyID>.size, nil, &pressed)
        let shortcut = Unmanaged<Shortcut>.fromOpaque(data).takeUnretainedValue()
        guard pressed.signature == Shortcut.signature, pressed.id == shortcut.key.id else {
          return OSStatus(eventNotHandledErr)
        }
        shortcut.action()
        return noErr
      }, 1, &type, Unmanaged.passUnretained(self).toOpaque(), &handler)
    guard status == noErr else { return }
    RegisterEventHotKey(
      key.code, key.modifiers, EventHotKeyID(signature: Self.signature, id: key.id),
      GetApplicationEventTarget(), OptionBits(exclusive ? kEventHotKeyExclusive : 0), &reference)
  }
  deinit {
    if let reference { UnregisterEventHotKey(reference) }
    if let handler { RemoveEventHandler(handler) }
  }
}

/// What a shortcut can do. Each action takes a combination of keys, one of a controller, or both.
enum ShortcutAction: String, CaseIterable, Identifiable {
  case session, translate, hide, overlay
  var id: Self { self }
  var title: String {
    switch self {
    case .session: "Start or stop"
    case .translate: "Translate now"
    case .hide: "Hide translations"
    case .overlay: "Turn reading off or on"
    }
  }
  var detail: String {
    switch self {
    case .session: "Works even when Ludoglot is in the background."
    case .translate: "In Manual, press again on a new page to translate it, or on the same page to hide the translation. In the other modes, reads right away and shows hidden translations again."
    case .hide: "Removes what is on screen, and Ludoglot stays on. In automatic modes, translations return with the next new text."
    case .overlay: "Hides the translations and stops the text recognition, but keeps the model loaded."
    }
  }
}

struct Combination: Equatable {
  var key: HotKey?
  var pad: [String] = []
  var isEmpty: Bool { key == nil && pad.isEmpty }
}

struct Shortcuts: Equatable {
  private var bindings: [ShortcutAction: Combination]
  static let standard = Shortcuts([
    .session: Combination(key: .t), .translate: Combination(key: .r),
    .hide: Combination(key: .x), .overlay: Combination(key: .h),
  ])
  private init(_ bindings: [ShortcutAction: Combination]) { self.bindings = bindings }

  subscript(action: ShortcutAction) -> Combination {
    get { bindings[action] ?? Combination() }
    set { bindings[action] = newValue }
  }

  /// The action that would also react to this combination.
  func conflict(_ key: HotKey, for action: ShortcutAction) -> ShortcutAction? {
    ShortcutAction.allCases.first { $0 != action && self[$0].key == key }
  }
  func conflict(_ pad: [String], for action: ShortcutAction) -> ShortcutAction? {
    let wanted = Set(pad)
    return ShortcutAction.allCases.first {
      let used = Set(self[$0].pad)
      // L1 alone would answer before L1 with Y.
      return $0 != action && !used.isEmpty && (used.isSubset(of: wanted) || wanted.isSubset(of: used))
    }
  }

  var saved: [String: [String: Any]] {
    var result: [String: [String: Any]] = [:]
    for action in ShortcutAction.allCases {
      result[action.rawValue] = ["key": self[action].key?.saved ?? "", "pad": self[action].pad]
    }
    return result
  }
  init(saved: [String: Any]?) {
    self = .standard
    var added: [ShortcutAction] = []
    for action in ShortcutAction.allCases {
      guard let data = saved?[action.rawValue] as? [String: Any] else {
        added.append(action)
        continue
      }
      self[action] = Combination(
        key: (data["key"] as? String).flatMap(HotKey.init(saved:)), pad: data["pad"] as? [String] ?? [])
    }
    // The default of an action added by an update never takes a combination chosen by the user.
    for action in added {
      if let key = self[action].key, conflict(key, for: action) != nil { self[action].key = nil }
    }
  }
}

/// Listens to the connected controllers. It never sends anything to them or to the game.
@MainActor final class Controllers {
  /// All the held buttons, and the ones that were just pressed.
  var pressed: (Set<String>, Set<String>) -> Void = { _, _ in }
  var changed: () -> Void = {}
  /// Grows at each press, also of a stick used as a direction.
  private(set) var count: UInt64 = 0
  private var held: [ObjectIdentifier: Set<String>] = [:]
  private var observers: [NSObjectProtocol] = []

  var names: [String] { GCController.controllers().map { $0.vendorName ?? "Controller" } }

  func start() {
    guard observers.isEmpty else { return }
    // The game has the focus while Ludoglot reads it.
    GCController.shouldMonitorBackgroundEvents = true
    for name in [Notification.Name.GCControllerDidConnect, .GCControllerDidDisconnect] {
      observers.append(
        NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) {
          [weak self] _ in MainActor.assumeIsolated { self?.attach() }
        })
    }
    attach()
  }

  private func attach() {
    let connected = GCController.controllers()
    held = held.filter { id, _ in connected.contains { ObjectIdentifier($0) == id } }
    for controller in connected {
      let id = ObjectIdentifier(controller)
      controller.handlerQueue = .main
      controller.physicalInputProfile.valueDidChangeHandler = { [weak self] profile, _ in
        MainActor.assumeIsolated { self?.update(id, Self.active(profile)) }
      }
    }
    changed()
  }

  func update(_ id: ObjectIdentifier, _ now: Set<String>) {
    let new = now.subtracting(held[id] ?? [])
    guard now != held[id] ?? [] else { return }
    held[id] = now
    if !new.isEmpty { count += 1 }
    pressed(now, new)
  }

  private static func active(_ profile: GCPhysicalInputProfile) -> Set<String> {
    var result = Set(profile.buttons.filter { $0.value.value > 0.5 }.keys)
    for (name, pad) in profile.dpads {
      let sides = [("Up", pad.up), ("Down", pad.down), ("Left", pad.left), ("Right", pad.right)]
      for (side, button) in sides where button.value > 0.5 { result.insert("\(name) \(side)") }
    }
    return result
  }

  /// The name printed on the connected controller, when there is one.
  static func label(_ pad: [String]) -> String {
    let profiles = GCController.controllers().map(\.physicalInputProfile)
    return pad.map { name in
      profiles.compactMap { $0.buttons[name]?.localizedName }.first ?? name
    }.joined(separator: " + ")
  }
}

enum InputCounter {
  /// How many times a key, a mouse button or the wheel was used. macOS gives these totals without
  /// any permission, and they do not say which key it was.
  static func total() -> UInt64 {
    let types: [CGEventType] = [
      .keyDown, .leftMouseDown, .rightMouseDown, .otherMouseDown, .scrollWheel,
    ]
    return types.reduce(0) {
      $0 + UInt64(CGEventSource.counterForEventType(.combinedSessionState, eventType: $1))
    }
  }
}
