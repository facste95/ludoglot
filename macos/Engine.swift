import Foundation

typealias Message = [String: Any]

@MainActor class Engine {
  private let process = Process()
  private let input = Pipe()
  private let output = Pipe()
  /// Keeps the order of the commands. A page can exceed the pipe and wait for the engine.
  private let writer = DispatchQueue(label: "engine.input", qos: .userInitiated)
  private var next = 0
  private var pending: [Int: (Message) -> Void] = [:]
  private var buffer = Data()
  var failure: (() -> Void)?

  func launch() throws {
    guard let resources = Bundle.main.resourceURL else { throw CocoaError(.fileNoSuchFile) }
    process.executableURL = resources.appendingPathComponent("python/bin/python3.12")
    process.arguments = [
      "-I", "-B", "-S", "-u", resources.appendingPathComponent("bridge.py").path,
    ]
    process.standardInput = input
    process.standardOutput = output
    process.standardError = FileHandle.nullDevice
    process.environment = [
      "PATH": "/usr/bin:/bin", "HOME": NSHomeDirectory(), "TMPDIR": NSTemporaryDirectory(),
    ]
    _ = fcntl(input.fileHandleForWriting.fileDescriptor, F_SETNOSIGPIPE, 1)
    try process.run()
    let stream = output.fileHandleForReading
    DispatchQueue.global(qos: .userInitiated).async { [weak self] in
      while true {
        let bytes = stream.availableData
        if bytes.isEmpty { break }
        DispatchQueue.main.async { self?.receive(bytes) }
      }
      DispatchQueue.main.async { self?.failed() }
    }
  }

  private func receive(_ data: Data) {
    buffer.append(data)
    while let end = buffer.firstIndex(of: 10) {
      let line = buffer[..<end]
      guard let reply = try? JSONSerialization.jsonObject(with: line) as? Message,
        let id = reply["id"] as? Int
      else {
        failed()
        return
      }
      buffer.removeSubrange(...end)
      pending.removeValue(forKey: id)?(reply)
    }
  }

  private func failed() {
    pending.removeAll()
    failure?()
  }

  func send(_ cmd: String, _ payload: Message = [:], reply: @escaping (Message) -> Void = { _ in })
  {
    guard process.isRunning else {
      failed()
      return
    }
    next += 1
    var item = payload
    item["id"] = next
    item["cmd"] = cmd
    pending[next] = reply
    guard var bytes = try? JSONSerialization.data(withJSONObject: item) else {
      failed()
      return
    }
    bytes.append(10)
    let stream = input.fileHandleForWriting
    writer.async { [weak self] in
      do { try stream.write(contentsOf: bytes) } catch {
        DispatchQueue.main.async { self?.failed() }
      }
    }
  }

  func quit() {
    failure = nil
    let stream = input.fileHandleForWriting
    let done = DispatchSemaphore(value: 0)
    writer.async {
      try? stream.close()
      done.signal()
    }
    // The app is about to end. Let the last command, such as a save, reach the engine.
    _ = done.wait(timeout: .now() + 2)
  }
}
