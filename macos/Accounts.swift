import Security
import SwiftUI

/// What a service needs to answer. The address is only for the compatible one.
struct Account: Codable, Equatable, Sendable {
  var token = ""
  var base = ""
}

/// Where the keys stay when Ludoglot is closed. The checks use a store of their own.
protocol AccountStore: Sendable {
  func load() throws -> [String: Account]
  func save(_ accounts: [String: Account]) throws
}

/// All the keys are one item, so macOS asks for permission once and not for each service.
struct Keychain: AccountStore {
  struct Failure: Error { let status: OSStatus }
  var service = "it.translategame.desktop"
  private var item: [CFString: Any] {
    [
      kSecClass: kSecClassGenericPassword, kSecAttrService: service, kSecAttrAccount: "accounts",
    ]
  }

  func load() throws -> [String: Account] {
    var query = item
    query[kSecReturnData] = true
    var found: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &found)
    if status == errSecItemNotFound { return [:] }
    guard status == errSecSuccess, let data = found as? Data else { throw Failure(status: status) }
    return try JSONDecoder().decode([String: Account].self, from: data)
  }

  func save(_ accounts: [String: Account]) throws {
    if accounts.isEmpty {
      let status = SecItemDelete(item as CFDictionary)
      guard [errSecSuccess, errSecItemNotFound].contains(status) else { throw Failure(status: status) }
      return
    }
    let value: [CFString: Any] = [
      kSecValueData: try JSONEncoder().encode(accounts), kSecAttrLabel: "Ludoglot API keys",
    ]
    var status = SecItemUpdate(item as CFDictionary, value as CFDictionary)
    if status == errSecItemNotFound {
      status = SecItemAdd(item.merging(value) { _, new in new } as CFDictionary, nil)
    }
    guard status == errSecSuccess else { throw Failure(status: status) }
  }
}

/// The keys of the online services, shared by every profile and every mode.
@MainActor final class Accounts: ObservableObject {
  enum Access { case unread, reading, ready, denied }
  static var store: AccountStore = Keychain()
  nonisolated static let keyed = ["openai", "claude", "gemini", "google"]
  nonisolated static let services = keyed + ["compatible"]

  @Published private(set) var access = Access.unread
  @Published private(set) var notice = ""
  @Published private var known: [String: Account] = [:]
  /// Called after a change by the user, with the service it concerns.
  var changed: (String) -> Void = { _ in }
  private let store = Accounts.store
  /// The permission of macOS can keep a request waiting, so none of them runs on the main thread.
  private let queue = DispatchQueue(label: "ludoglot.accounts")
  private var waiting: Task<Void, Never>?

  subscript(service: String) -> Account {
    get { known[service] ?? Account() }
    set {
      guard access == .ready, newValue != self[service] else { return }
      var next = newValue
      // A token belongs to the address it was written for.
      if next.base != self[service].base { next.token = "" }
      known[service] = next == Account() ? nil : next
      changed(service)
      saveSoon()
    }
  }

  /// Reads the keys the first time that something needs them.
  func open() {
    guard access == .unread || access == .denied else { return }
    access = .reading
    let store = self.store
    queue.async {
      let result = Result { try store.load() }
      DispatchQueue.main.async {
        switch result {
        case .success(let accounts):
          self.known = accounts
          self.access = .ready
        case .failure: self.access = .denied
        }
      }
    }
  }

  func removeAll() {
    let services = known.keys
    known = [:]
    access = .ready
    services.forEach(changed)
    saveSoon()
    flush()
  }

  /// Waits for the end of the typing.
  private func saveSoon() {
    waiting?.cancel()
    notice = "Saving…"
    waiting = Task {
      try? await Task.sleep(for: .seconds(0.8))
      if !Task.isCancelled { write() }
    }
  }

  private func write() {
    waiting = nil
    let store = self.store, accounts = known
    queue.async {
      let saved = (try? store.save(accounts)) != nil
      DispatchQueue.main.async {
        guard self.waiting == nil else { return }
        self.notice =
          saved ? "Saved in the Keychain." : "Could not save the keys. They last until you quit."
      }
    }
  }

  /// Saves the last change before the app ends.
  func flush() {
    guard let waiting else { return }
    waiting.cancel()
    write()
    let done = DispatchSemaphore(value: 0)
    queue.async { done.signal() }
    _ = done.wait(timeout: .now() + 2)
  }
}

@MainActor struct AccountsPane: View {
  @ObservedObject var state: MacState
  @ObservedObject var accounts: Accounts
  @State private var removing = false

  var body: some View {
    Form {
      if accounts.access == .denied {
        Section {
          LabeledContent {
            Button("Try again") { accounts.open() }
          } label: {
            Label("Ludoglot cannot read the saved keys", systemImage: "lock.trianglebadge.exclamationmark")
            Text("Choose Always Allow when macOS asks for access to the Keychain.")
          }
        }
      }
      Section {
        ForEach(Accounts.keyed, id: \.self) { service in
          SecureField(text: field(service, \.token), prompt: Text("Not set")) {
            Text(title(service))
            detail(service)
          }
        }
      } header: {
        purpose(
          "API keys",
          "Saved in the Keychain of this Mac, for every profile and every mode. Each key is sent only to its own service.")
      }
      Section("OpenAI-compatible server") {
        TextField(
          text: field("compatible", \.base), prompt: Text(verbatim: "http://192.168.1.20:11434/v1")
        ) {
          Text("API endpoint")
          Text("HTTP is only available on a local network without a token.")
        }
        SecureField(text: field("compatible", \.token), prompt: Text("Optional")) {
          Text("Token")
          Text("Cleared when the endpoint changes.")
        }
        .disabled(accounts["compatible"].base.isEmpty)
      }
      Section("Codex CLI and Claude Code CLI") {
        Text("They use the account you signed in to with their own command. No key is needed here.")
          .foregroundStyle(.secondary)
      }
      Section {
        LabeledContent(accounts.access == .reading ? "Reading the saved keys…" : accounts.notice) {
          Button("Remove all keys…", role: .destructive) { removing = true }
            .confirmationDialog("Remove all keys from this Mac?", isPresented: $removing) {
              Button("Remove", role: .destructive) { accounts.removeAll() }
              Button("Cancel", role: .cancel) {}
            }
            .disabled(accounts.access == .reading)
        }
      }
    }
    .formStyle(.grouped)
    .disabled(state.active)
    .onAppear { accounts.open() }
    .onDisappear { accounts.flush() }
  }

  private func title(_ service: String) -> String {
    service == "google" ? "Google Cloud Translation" : providerNames[service] ?? service
  }
  @ViewBuilder private func detail(_ service: String) -> some View {
    let uses = [("Translation", state.translation), ("Context", state.effectiveAnalysis)]
      .filter { $0.1.provider == service }.map(\.0)
    if !uses.isEmpty { Text("In use · " + uses.joined(separator: ", ")) }
  }
  private func field(_ service: String, _ part: WritableKeyPath<Account, String>) -> Binding<String> {
    Binding(
      get: { accounts[service][keyPath: part] },
      set: {
        accounts[service][keyPath: part] = $0.trimmingCharacters(in: .whitespacesAndNewlines)
      })
  }
}
