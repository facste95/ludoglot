import SwiftUI

/// What Ludoglot did in the last minutes, without any text of the game. It stays in memory only.
/// Apart from MacState, so that a new line does not redraw the settings.
@MainActor final class ActivityLog: ObservableObject {
  struct Line: Identifiable {
    let id: Int
    var time: Date
    let text: String
    let problem: Bool
    var count = 1
  }
  static let limit = 200
  @Published private(set) var lines: [Line] = []
  private var last = 0

  func add(_ text: String, problem: Bool = false) {
    if let line = lines.last, line.text == text {
      lines[lines.count - 1].time = Date()
      lines[lines.count - 1].count += 1
      return
    }
    last += 1
    lines.append(Line(id: last, time: Date(), text: text, problem: problem))
    if lines.count > Self.limit { lines.removeFirst(lines.count - Self.limit) }
  }
  func clear() { lines = [] }

  static func clock(_ time: Date) -> String {
    time.formatted(.dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits).second(.twoDigits))
  }
  var text: String {
    lines.map { Self.clock($0.time) + "  " + $0.text + ($0.count > 1 ? " ×\($0.count)" : "") }
      .joined(separator: "\n")
  }
}

struct ActivityList: View {
  @ObservedObject var log: ActivityLog

  var body: some View {
    VStack(alignment: .leading, spacing: 6) {
      HStack {
        Text("Activity").font(.headline)
        Text("Kept until you quit. Never includes game text.").font(.callout)
          .foregroundStyle(.secondary)
        Spacer()
        Button("Copy") {
          NSPasteboard.general.clearContents()
          NSPasteboard.general.setString(log.text, forType: .string)
        }.disabled(log.lines.isEmpty)
        Button("Clear") { log.clear() }.disabled(log.lines.isEmpty)
      }
      ScrollView {
        LazyVStack(alignment: .leading, spacing: 3) {
          if log.lines.isEmpty {
            Text("Nothing yet. Start a translation to see each step here.")
              .foregroundStyle(.secondary)
          }
          ForEach(log.lines.reversed()) { line in
            HStack(alignment: .firstTextBaseline, spacing: 10) {
              Text(ActivityLog.clock(line.time)).monospacedDigit().foregroundStyle(.secondary)
              if line.problem {
                Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                  .accessibilityLabel("Problem")
              }
              Text(line.text + (line.count > 1 ? " ×\(line.count)" : ""))
                .textSelection(.enabled)
            }
          }
        }
        .font(.callout)
        .frame(maxWidth: .infinity, alignment: .leading)
      }
      .frame(height: 130)
    }
  }
}

/// A small symbol at the top right of the game. It says that a press was received, that a page is
/// being translated, or why it is not.
@MainActor final class StatusBadge {
  enum Content: Equatable {
    case busy(String), done, note(String, problem: Bool)
  }
  private let panel = NSPanel(
    contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
    backing: .buffered, defer: false)
  private var expiry: Task<Void, Never>?
  private(set) var content: Content?
  var busy: Bool { if case .busy = content { true } else { false } }

  init() {
    panel.passThrough()
  }

  func show(_ new: Content, on frame: CGRect) {
    let area = frame.cocoaFrame
    if new != content {
      content = new
      expiry?.cancel()
      let view = NSHostingView(rootView: BadgeView(content: new))
      panel.contentView = view
      panel.setContentSize(view.fittingSize)
      if let seconds = new.duration {
        expiry = Task { [weak self] in
          try? await Task.sleep(for: .seconds(seconds))
          if !Task.isCancelled { self?.hide() }
        }
      }
    }
    let size = panel.frame.size
    let origin = CGPoint(x: area.maxX - size.width - 14, y: area.maxY - size.height - 14)
    if panel.frame.origin != origin { panel.setFrameOrigin(origin) }
    if !panel.isVisible { panel.orderFrontRegardless() }
  }

  func hide() {
    guard content != nil else { return }
    content = nil
    expiry?.cancel()
    panel.orderOut(nil)
    panel.contentView = nil
  }
}

extension StatusBadge.Content {
  /// Work stays in view until it ends. A sentence needs the time to be read.
  fileprivate var duration: Double? {
    switch self {
    case .busy: nil
    case .done: 0.9
    case .note(let text, _): 2 + Double(text.count) / 25
    }
  }
}

private struct BadgeView: View {
  let content: StatusBadge.Content

  var body: some View {
    HStack(spacing: 8) {
      switch content {
      case .busy(let text):
        if !text.isEmpty { Text(text) }
        ZStack {
          Image(systemName: "character.bubble").font(.system(size: 12, weight: .medium))
          ProgressView().progressViewStyle(Ring())
        }.frame(width: 28, height: 28)
      case .done:
        Image(systemName: "checkmark").font(.system(size: 13, weight: .bold))
          .frame(width: 28, height: 28)
      case .note(let text, let problem):
        Image(systemName: problem ? "exclamationmark.triangle.fill" : "character.bubble")
          .foregroundStyle(problem ? .yellow : .white)
        Text(text).lineLimit(3).fixedSize(horizontal: false, vertical: true)
          .frame(maxWidth: 300, alignment: .leading).fixedSize()
      }
    }
    .font(.system(size: 12, weight: .medium))
    .foregroundStyle(.white)
    .padding(plain ? 2 : 0)
    .padding(.horizontal, plain ? 0 : 12)
    .padding(.vertical, plain ? 0 : 6)
    .background(.black.opacity(0.6), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    .fixedSize()
  }

  private var plain: Bool {
    switch content {
    case .busy(let text): text.isEmpty
    case .done: true
    case .note: false
    }
  }
}

/// A turning arc around the symbol.
private struct Ring: ProgressViewStyle {
  @State private var turning = false
  @Environment(\.accessibilityReduceMotion) private var still

  func makeBody(configuration: Configuration) -> some View {
    Circle().trim(from: 0, to: still ? 1 : 0.7)
      .stroke(.white.opacity(0.9), style: StrokeStyle(lineWidth: 2, lineCap: .round))
      .rotationEffect(.degrees(turning ? 360 : 0))
      .animation(still ? nil : .linear(duration: 0.9).repeatForever(autoreverses: false), value: turning)
      .onAppear { turning = true }
      .padding(1)
  }
}

extension NSPanel {
  /// Above the game and invisible to clicks. The reading captures only the window of the game, so it
  /// never sees its own translations, while a screenshot of the user shows them.
  func passThrough() {
    level = .floating
    collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
    ignoresMouseEvents = true
    isOpaque = false
    backgroundColor = .clear
    hasShadow = false
  }
}
