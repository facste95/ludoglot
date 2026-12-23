import SwiftUI

/// Stands in for the Keychain, so the checks never touch the keys of who uses this Mac.
final class MemoryStore: AccountStore, @unchecked Sendable {
  struct Refused: Error {}
  private let lock = NSLock()
  private var kept: [String: Account] = [:]
  private var refusing = false
  var refuse: Bool {
    get { lock.withLock { refusing } }
    set { lock.withLock { refusing = newValue } }
  }
  var saved: [String: Account] { lock.withLock { kept } }
  func load() throws -> [String: Account] {
    if refuse { throw Refused() }
    return saved
  }
  func save(_ accounts: [String: Account]) throws {
    if refuse { throw Refused() }
    lock.withLock { kept = accounts }
  }
}

extension Check {
  /// Keys survive a change of service, a change of profile and a new start of the app.
  @MainActor static func checkAccounts() async throws {
    let store = MemoryStore()
    Accounts.store = store
    defer { Accounts.store = MemoryStore() }
    var state = MacState(engine: ScriptedEngine())
    precondition(state.accounts.access == .unread, "the Keychain is read only when needed")
    state.translation.provider = "openai"
    precondition(state.configurationIssue?.contains("Reading") == true)
    try await expect("no keys yet", within: 2) { state.accounts.access == .ready }
    precondition(state.configurationIssue == "Add the OpenAI key in Accounts.")
    state.consent = true
    state.accounts["openai"].token = "one"
    precondition(!state.consent, "another key needs a new confirmation")
    state.translation.model = "a-model"
    precondition(state.configurationIssue == nil && state.translation.json["token"] == "one")
    state.translation.provider = "local"
    precondition(state.translation.token.isEmpty, "the key goes only to its own service")
    state.analysis.provider = "openai"
    precondition(state.analysis.token == "one", "shared by every mode")
    state.analysis.provider = "off"
    state.translation.provider = "openai"
    precondition(state.translation.valid && state.translation.model == "a-model")

    state.accounts["compatible"].base = "http://localhost:1/v1"
    state.accounts["compatible"].token = "two"
    state.accounts["compatible"].base = "http://localhost:2/v1"
    precondition(state.accounts["compatible"].token.isEmpty, "never sent to another address")
    precondition(store.saved.isEmpty, "not at every letter")
    state.accounts.flush()
    precondition(store.saved.keys.sorted() == ["compatible", "openai"])

    store.refuse = true
    state = MacState(engine: ScriptedEngine())
    state.accounts.open()
    try await expect("refused", within: 2) { state.accounts.access == .denied }
    state.accounts["openai"].token = "lost"
    precondition(state.accounts["openai"].token.isEmpty, "never over keys it could not read")
    state.translation.provider = "openai"
    try await expect("asked again", within: 2) { state.accounts.access == .denied }
    precondition(state.configurationIssue?.contains("Accounts") == true)
    store.refuse = false
    state.accounts.open()
    try await expect("read again", within: 2) { state.accounts["openai"].token == "one" }
    state.accounts.removeAll()
    precondition(store.saved.isEmpty && !state.translation.valid, "removed")
  }
}
