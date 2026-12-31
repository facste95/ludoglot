import Foundation

let providerNames = [
  "joint": "Combine with translation", "codex": "Codex CLI", "claude-code": "Claude Code CLI",
  "local": "On this Mac",
  "google": "Google Translate · Cloud API",
  "google-free": "Google Translate (free, unofficial)",
  "gemini": "Google Gemini",
  "claude": "Anthropic Claude",
  "openai": "OpenAI",
  "compatible": "OpenAI-compatible",
  "off": "Off",
]

struct MacChoice {
  var provider: String
  var effort = ""
  var model = ""
  var token = ""
  var base = ""
  var models: [String] = []
  var remote: Bool { !["off", "local", "joint"].contains(provider) }
  /// Google only translates: it reads no notes and has no model to choose.
  var google: Bool { ["google", "google-free"].contains(provider) }
  /// What the service still needs from the Accounts tab.
  var missing: String? {
    guard Accounts.services.contains(provider) else { return nil }
    if provider == "compatible" { return base.isEmpty ? "server address" : nil }
    return token.isEmpty ? "\(providerNames[provider] ?? provider) key" : nil
  }
  /// The service and the model, as in the activity.
  var label: String {
    (providerNames[provider] ?? provider) + (model.isEmpty ? "" : " · " + model)
  }
  var extraEfforts: Bool {
    (provider == "openai" && model == "gpt-6-luna")
      || (provider == "claude" && model == "claude-haiku-5-5")
  }
  var valid: Bool {
    if ["off", "joint"].contains(provider) { return true }
    return !model.isEmpty && missing == nil
  }
  var json: [String: String] {
    ["provider": provider, "model": model, "token": token, "base": base, "effort": effort]
  }
  /// A service starts with the model it had the last time, if there was one.
  mutating func changed(from old: Self, local: String, last: Self? = nil) {
    if provider != old.provider {
      if let last {
        self = last
        return
      }
      self = MacChoice(provider: provider, model: provider == "local" ? local : "")
      if google { model = "nmt" }
      if provider == "codex" { models = ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6-luna"] }
      if provider == "claude-code" { models = ["sonnet", "opus", "haiku", "claude-fable-5-2"] }
      if !models.isEmpty { model = models[0] }
    }
    if !extraEfforts && ["none", "max"].contains(effort) { effort = "" }
    // These models reason unless they are told not to, and a page then takes much longer.
    if extraEfforts && model != old.model && effort.isEmpty { effort = "none" }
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
