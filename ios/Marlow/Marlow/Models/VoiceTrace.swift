import AVFoundation
import Foundation
import os

/// Voice mode's diagnostics: what happened to each spoken sentence and to the
/// audio around it. A reply cut off about halfway through, once, while Mike
/// demoed it (2026-12-13), and nothing on the phone said why: a route change
/// dropped queued sentences silently, and the voice's own early stop leaves
/// nothing at all. Every line goes to the unified log at `.notice` (which
/// persists, like dictation's) and to a small file in Application Support,
/// which `xcrun devicectl device copy from` reads over wifi without root, as
/// `log collect` from a phone needs.
///
/// Counts, timings and route names only. Never the text being spoken.
enum VoiceTrace {
    private static let log = Logger(subsystem: "com.marlow.app", category: "voice")
    /// File writes stay off the main thread and in order.
    private static let queue = DispatchQueue(label: "com.marlow.voice.trace", qos: .utility)
    private static let file: TraceFile? = {
        guard let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
        else { return nil }
        try? FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
        return TraceFile(url: support.appendingPathComponent("voice-trace.log"), limit: 256 * 1024)
    }()
    private static let stamp: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f
    }()

    static func note(_ message: String) {
        log.notice("\(message, privacy: .public)")
        write(message)
    }

    static func error(_ message: String) {
        log.error("\(message, privacy: .public)")
        write("ERROR " + message)
    }

    private static func write(_ message: String) {
        let line = stamp.string(from: Date()) + " " + message
        queue.async { file?.append(line) }
    }

    /// The current output route, e.g. "Speaker", "BluetoothHFP:AirPods".
    static func route() -> String {
        let outputs = AVAudioSession.sharedInstance().currentRoute.outputs
        guard !outputs.isEmpty else { return "none" }
        return outputs.map { "\($0.portType.rawValue):\($0.portName)" }.joined(separator: ",")
    }
}

/// An append-only log file that rolls over to `<name>.1` once it passes
/// `limit` bytes, so the pair never holds much more than twice that.
/// Not thread-safe: `VoiceTrace` calls it from one serial queue.
final class TraceFile {
    private let url: URL
    private let previous: URL
    private let limit: Int

    init(url: URL, limit: Int) {
        self.url = url
        self.previous = URL(fileURLWithPath: url.path + ".1")
        self.limit = limit
    }

    func append(_ line: String) {
        let data = Data((line + "\n").utf8)
        let fm = FileManager.default
        let size = (try? fm.attributesOfItem(atPath: url.path)[.size] as? Int) ?? 0
        if size > 0, size + data.count > limit {
            try? fm.removeItem(at: previous)
            try? fm.moveItem(at: url, to: previous)
        }
        guard let handle = try? FileHandle(forWritingTo: url) else {
            try? data.write(to: url)
            return
        }
        defer { try? handle.close() }
        _ = try? handle.seekToEnd()
        try? handle.write(contentsOf: data)
    }
}
