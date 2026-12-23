import SwiftUI

@MainActor struct ShortcutsPane: View {
  @ObservedObject var state: MacState
  @State private var recording: Slot?
  @State private var problem: (slot: Slot, text: String)?
  @State private var monitor: Any?

  struct Slot: Hashable {
    let action: ShortcutAction
    let pad: Bool
  }

  var body: some View {
    Form {
      Section {
        ForEach(ShortcutAction.allCases) { action in
          VStack(alignment: .leading, spacing: 8) {
            Text(action.title).font(.headline)
            Text(action.detail).font(.callout).foregroundStyle(.secondary)
            row(Slot(action: action, pad: false), "Keyboard")
            row(Slot(action: action, pad: true), "Controller")
          }.padding(.vertical, 4)
        }
      } footer: {
        Text(
          "Keyboard combinations need Control, Option or Command, or a function key. The game also receives the controller buttons, so choose ones it does not use."
        )
        .foregroundStyle(.secondary)
        .frame(maxWidth: .infinity, alignment: .leading)
      }
      Section("Connected controllers") {
        if state.controllers.isEmpty {
          Text("None. Connect a controller to record its buttons.").foregroundStyle(.secondary)
        }
        ForEach(Array(state.controllers.enumerated()), id: \.offset) { _, name in
          Label(name, systemImage: "gamecontroller")
        }
      }
      Section {
        Button("Restore defaults") {
          stop()
          problem = nil
          state.resetShortcuts()
        }.disabled(state.shortcuts == .standard)
      }
    }
    .formStyle(.grouped)
    .disabled(state.active)
    .onDisappear(perform: stop)
    .onChange(of: state.active) { _, active in if active { stop() } }
  }

  @ViewBuilder private func row(_ slot: Slot, _ title: String) -> some View {
    let combination = state.shortcuts[slot.action]
    let value = slot.pad ? Controllers.label(combination.pad) : combination.key?.label ?? ""
    LabeledContent(title) {
      if recording == slot {
        Text(slot.pad ? "Press and release the buttons…" : "Press the keys…")
          .foregroundStyle(Color.accentColor)
        Button("Cancel", action: stop)
      } else {
        Text(value.isEmpty ? "Not set" : value)
          .foregroundStyle(value.isEmpty ? .secondary : .primary)
        Button(value.isEmpty ? "Record" : "Change") { record(slot) }
          .disabled(slot.pad && state.controllers.isEmpty)
          .accessibilityLabel("Record \(slot.action.title), \(title.lowercased())")
        Button("Remove", systemImage: "xmark.circle") {
          problem = nil
          if slot.pad { state.setPad([], for: slot.action) } else { state.setKey(nil, for: slot.action) }
        }
        .labelStyle(.iconOnly).buttonStyle(.borderless).disabled(value.isEmpty)
        .accessibilityLabel("Remove \(slot.action.title), \(title.lowercased())")
      }
    }
    if let problem, problem.slot == slot {
      Label(problem.text, systemImage: "exclamationmark.triangle").font(.callout)
        .foregroundStyle(.orange)
    }
  }

  private func record(_ slot: Slot) {
    stop()
    problem = nil
    recording = slot
    if slot.pad {
      state.beginRecording { pad in
        recording = nil
        report(slot, pad.count > 4 ? "Use at most four buttons." : state.setPad(pad, for: slot.action))
      }
      return
    }
    state.beginRecording()
    monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
      MainActor.assumeIsolated {
        if event.keyCode == 53 && HotKey(event) == nil {
          stop()
        } else if let key = HotKey(event) {
          stop()
          report(slot, state.setKey(key, for: slot.action))
        } else {
          report(slot, "Add Control, Option or Command, or use a function key.")
        }
      }
      return nil
    }
  }

  private func report(_ slot: Slot, _ text: String?) {
    problem = text.map { (slot, $0) }
  }

  private func stop() {
    if let monitor { NSEvent.removeMonitor(monitor) }
    monitor = nil
    guard recording != nil else { return }
    recording = nil
    state.endRecording()
  }
}
