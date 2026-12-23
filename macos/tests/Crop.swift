import AppKit

extension Check {
  static func checkPickerFit() {
    let screen = CGRect(x: -1280, y: 30, width: 1280, height: 720)
    let huge = CGRect(x: -2400, y: -300, width: 2560, height: 1440)
    let controls = CGSize(width: 180, height: 45)
    let panel = Selection.panel(for: huge, in: screen, controls: controls)
    precondition(screen.contains(panel), "preview and controls must stay on the display")
    precondition(panel.width / (panel.height - controls.height) == huge.width / huge.height)
  }

  /// Drags are drafts until confirmed. The previous confirmed selection survives Escape.
  @MainActor static func checkCropPicker(_ target: GameWindow) {
    let engine = ScriptedEngine()
    let state = MacState(engine: engine)
    state.windows = [target]
    state.selected = target.id
    state.permission = true
    let original = CGRect(x: 0.1, y: 0.3, width: 0.8, height: 0.4)
    state.band = "custom"
    state.area = original
    var present = true
    state.locate = { present ? ($0, false) : nil }
    state.scan = { _, _, _, _, _, _, _ in preconditionFailure("selection must not read text") }

    func drag(_ picker: AreaPicker) {
      guard let window = picker.window else { preconditionFailure("missing picker") }
      func event(_ type: NSEvent.EventType, _ x: CGFloat, _ y: CGFloat) -> NSEvent {
        let point = CGPoint(x: x * picker.bounds.width, y: y * picker.bounds.height)
        return NSEvent.mouseEvent(
          with: type, location: picker.convert(point, to: nil), modifierFlags: [],
          timestamp: 0, windowNumber: window.windowNumber, context: nil,
          eventNumber: 1, clickCount: 1, pressure: 1)!
      }
      picker.mouseDown(with: event(.leftMouseDown, 0.125, 0.25))
      picker.mouseUp(with: event(.leftMouseUp, 0.875, 0.75))
    }
    func key(_ code: UInt16, in picker: AreaPicker) {
      picker.keyDown(
        with: NSEvent.keyEvent(
          with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0,
          windowNumber: picker.window!.windowNumber, context: nil, characters: "",
          charactersIgnoringModifiers: "", isARepeat: false, keyCode: code)!)
    }
    enum Action { case cancel, lost, confirm }
    for action in [Action.cancel, .lost, .confirm] {
      present = true
      RunLoop.main.perform(inModes: [.modalPanel]) {
        MainActor.assumeIsolated {
          guard
            let picker = NSApp.modalWindow?.contentView?.subviews.compactMap({ $0 as? AreaPicker })
              .first
          else {
            preconditionFailure("no preview")
          }
          drag(picker)
          let keyPress = Timer(timeInterval: 0.1, repeats: false) { _ in
            MainActor.assumeIsolated {
              present = action != .lost
              key(action == .cancel ? 53 : 36, in: picker)
            }
          }
          RunLoop.main.add(keyPress, forMode: .modalPanel)
        }
      }
      state.selectArea()
      if action == .confirm {
        precondition(state.area == CGRect(x: 0.125, y: 0.25, width: 0.75, height: 0.5))
      } else {
        precondition(state.area == original, "the confirmed area must survive a cancelled or invalid edit")
        if action == .lost {
          precondition(
            state.status.contains("Window unavailable"), "source closed during edit")
        }
      }
      precondition(state.band == "custom" && !state.active && engine.sent.isEmpty)
    }
  }
}
