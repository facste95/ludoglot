import SwiftUI

/// A screen of the game that this Mac recognizes. The values it does not show are kept as they are.
struct LearnedScreen: Identifiable {
  let id = UUID()
  var data: Message

  var name: String {
    get { data["name"] as? String ?? "" }
    set { data["name"] = String(newValue.prefix(40)) }
  }
  var skip: Bool {
    get { data["skip"] as? Bool ?? false }
    set { data["skip"] = newValue }
  }
  var zones: [Zone] {
    get { (data["zones"] as? [Message] ?? []).map { Zone(data: $0) } }
    set { data["zones"] = newValue.map(\.data) }
  }

  struct Zone {
    var data: Message
    var name: String {
      let name = data["name"] as? String ?? ""
      return name.isEmpty ? (data["role"] as? String ?? "").capitalized : name
    }
    var unit: String {
      get { data["unit"] as? String ?? "paragraph" }
      set { data["unit"] = newValue }
    }
    var box: CGRect {
      guard let b = data["box"] as? [Double], b.count == 4 else { return .zero }
      return CGRect(x: b[0], y: b[1], width: b[2], height: b[3])
    }
    var background: String? {
      get { data["background"] as? String }
      set { data["background"] = newValue ?? NSNull() }
    }
    var color: String? {
      get { data["color"] as? String }
      set { data["color"] = newValue ?? NSNull() }
    }
    /// The colours were chosen by the user, so the ones of the game no longer count.
    var fixed: Bool {
      get { data["fixed"] as? Bool ?? false }
      set {
        data["fixed"] = newValue
        if newValue {
          background = background ?? "#0c111a"
          color = color ?? "#ffffff"
        }
      }
    }
  }
}

@MainActor struct ScreensPane: View {
  @ObservedObject var state: MacState
  @State private var forgetting: LearnedScreen?
  @State private var forgettingAll = false
  @State private var open: Set<UUID> = []

  var body: some View {
    Group {
      if state.profile.isEmpty {
        ContentUnavailableView(
          "No profile selected", systemImage: "gamecontroller",
          description: Text("Select a profile in Window to see the screens of its game."))
      } else if state.active {
        ContentUnavailableView(
          "Translation active", systemImage: "rectangle.3.group",
          description: Text("Stop translation to change the learned screens."))
      } else {
        list
      }
    }
    .onAppear { state.loadScreens() }
    .onChange(of: state.profile) { _, _ in state.loadScreens() }
    .onChange(of: state.syncingTerms) { _, busy in if !busy { state.loadScreens() } }
  }

  private var list: some View {
    Form {
      Section {
        ScreenSwitches(state: state)
        if state.deepActive && state.effectiveReader.provider == "off" {
          Label("Choose its model in Modes.", systemImage: "exclamationmark.triangle")
        }
      } header: {
        purpose(
          "Screens of this game",
          "A screen is a kind of page, such as the main menu or a dialogue. Ludoglot saves where its parts are, without text or pictures.")
      }
      Section {
        if state.screens.isEmpty {
          Text("None yet. With Deep analysis on, each new page you translate appears here.")
            .foregroundStyle(.secondary)
        }
        ForEach(state.screens) { screen in
          DisclosureGroup(
            isExpanded: Binding(
              get: { open.contains(screen.id) },
              set: { if $0 { open.insert(screen.id) } else { open.remove(screen.id) } })
          ) {
            details(screen)
          } label: {
            LabeledContent(screen.name.isEmpty ? "Unnamed screen" : screen.name) {
              Text(
                screen.skip
                  ? "Not translated"
                  : screen.zones.count == 1 ? "1 zone" : "\(screen.zones.count) zones")
            }
          }
        }
      } header: {
        HStack {
          Text("Learned · \(state.screens.count)")
          Spacer()
          Button("Forget all…", role: .destructive) { forgettingAll = true }
            .disabled(state.screens.isEmpty)
            .alert("Forget every screen of this game?", isPresented: $forgettingAll) {
              Button("Forget all", role: .destructive) {
                state.screens = []
                state.saveScreens()
              }
              Button("Cancel", role: .cancel) {}
            } message: {
              Text("Their zones and colors are deleted. Deep analysis can learn them again.")
            }
        }
      }
    }
    .formStyle(.grouped)
    .alert(
      "Forget this screen?",
      isPresented: Binding(get: { forgetting != nil }, set: { if !$0 { forgetting = nil } }),
      presenting: forgetting
    ) { screen in
      Button("Forget", role: .destructive) {
        state.screens.removeAll { $0.id == screen.id }
        state.saveScreens()
      }
      Button("Cancel", role: .cancel) {}
    } message: { _ in
      Text("Its zones and colors are deleted. Deep analysis can learn it again.")
    }
  }

  @ViewBuilder private func details(_ screen: LearnedScreen) -> some View {
    let item = binding(screen)
    TextField("Name", text: item.name, prompt: Text("For example, Pause menu"))
    ZoneMap(zones: screen.zones).frame(height: 150)
    Toggle(isOn: item.skip) {
      Text("Do not translate this screen")
      Text("Useful for maps, loading screens or action phases.")
    }
    if !screen.skip {
      ForEach(screen.zones.indices, id: \.self) { i in
        ZoneFields(
          number: i + 1,
          zone: Binding(
            get: { i < item.wrappedValue.zones.count ? item.wrappedValue.zones[i] : screen.zones[i] },
            set: { if i < item.wrappedValue.zones.count { item.wrappedValue.zones[i] = $0 } }))
      }
    }
    Button("Forget this screen…", role: .destructive) { forgetting = screen }
  }

  private func binding(_ screen: LearnedScreen) -> Binding<LearnedScreen> {
    Binding(
      get: { state.screens.first { $0.id == screen.id } ?? screen },
      set: { value in
        guard let i = state.screens.firstIndex(where: { $0.id == screen.id }) else { return }
        state.screens[i] = value
        state.saveScreens()
      })
  }
}

private struct ZoneMap: View {
  let zones: [LearnedScreen.Zone]

  var body: some View {
    GeometryReader { space in
      ZStack(alignment: .topLeading) {
        RoundedRectangle(cornerRadius: 6).fill(.black.opacity(0.75))
        ForEach(zones.indices, id: \.self) { i in
          let zone = zones[i]
          let area = zone.box.scaled(to: space.size)
          Text("\(i + 1)")
            .font(.caption2.weight(.semibold))
            .foregroundStyle(Color(hex: zone.color ?? "#ffffff"))
            .frame(width: max(12, area.width), height: max(12, area.height))
            .background(Color(hex: zone.background ?? "#333a44").opacity(zone.unit == "ignore" ? 0.3 : 1))
            .overlay(Rectangle().strokeBorder(.white.opacity(0.45)))
            .offset(x: area.minX, y: area.minY)
        }
      }
    }
    .aspectRatio(16 / 10, contentMode: .fit)
    .frame(maxWidth: .infinity)
    .accessibilityLabel("Map of the zones of this screen")
  }
}

@MainActor private struct ZoneFields: View {
  let number: Int
  @Binding var zone: LearnedScreen.Zone

  var body: some View {
    VStack(alignment: .leading) {
      Picker(selection: $zone.unit) {
        Text("One block").tag("paragraph")
        Text("Separate labels").tag("line")
        Text("Do not translate").tag("ignore")
      } label: {
        Text("\(number) · \(zone.name)")
        let b = zone.box
        Text(
          "\(percent(b.minX)), \(percent(b.minY)) · \(percent(b.width)) × \(percent(b.height))"
        )
      }
      if zone.unit != "ignore" {
        Picker("Colors", selection: $zone.fixed) {
          Text("From the game").tag(false)
          Text("Chosen").tag(true)
        }
        if zone.fixed {
          HStack {
            ColorPicker("Background", selection: color($zone.background), supportsOpacity: false)
            ColorPicker("Text", selection: color($zone.color), supportsOpacity: false)
          }
        }
      }
    }
  }

  private func percent(_ value: CGFloat) -> String { "\(Int((value * 100).rounded()))%" }
  private func color(_ value: Binding<String?>) -> Binding<Color> {
    Binding(
      get: { Color(hex: value.wrappedValue ?? "#ffffff") },
      set: { if let hex = $0.hex { value.wrappedValue = hex } })
  }
}

extension Color {
  init(hex: String) {
    let n = UInt32(hex.dropFirst(), radix: 16) ?? 0
    self.init(
      .sRGB, red: Double(n >> 16) / 255, green: Double((n >> 8) & 255) / 255,
      blue: Double(n & 255) / 255)
  }
  var hex: String? {
    guard let rgb = NSColor(self).usingColorSpace(.sRGB) else { return nil }
    let bytes = [rgb.redComponent, rgb.greenComponent, rgb.blueComponent].map {
      Int((max(0, min(1, $0)) * 255).rounded())
    }
    return String(format: "#%02x%02x%02x", bytes[0], bytes[1], bytes[2])
  }
}
