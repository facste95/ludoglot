import SwiftUI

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
        state.accounts.flush()
        state.engine.quit()
      }
    }.defaultSize(width: 840, height: 660)
    MenuBarExtra(
      "Ludoglot",
      systemImage: state.suspended ? "captions.bubble" : "captions.bubble.fill",
      isInserted: Binding(get: { state.active }, set: { _ in })
    ) {
      Button(state.suspended ? "Turn reading on" : "Turn reading off") { state.toggleOverlay() }
      Button("Hide translations") { state.hideTranslations() }.disabled(state.suspended)
      if state.manual || state.onInput || state.hidden {
        Button("Translate now") { state.translateNow() }.disabled(state.suspended)
      }
      Divider()
      Button("Stop") { state.stop() }
    }
  }
}
