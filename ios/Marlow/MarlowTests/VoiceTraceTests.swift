import XCTest
@testable import Marlow

/// The voice trace file: what a cut-off reply leaves behind to read later.
/// It has to keep the newest lines and stay small on a phone that runs voice
/// mode for months.
final class VoiceTraceTests: XCTestCase {
    private var dir: URL!

    override func setUpWithError() throws {
        dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    }

    override func tearDownWithError() throws {
        try? FileManager.default.removeItem(at: dir)
    }

    private func lines(_ url: URL) -> [String] {
        guard let text = try? String(contentsOf: url, encoding: .utf8) else { return [] }
        return text.split(separator: "\n").map(String.init)
    }

    func testAppendsLinesInOrder() {
        let url = dir.appendingPathComponent("voice-trace.log")
        let file = TraceFile(url: url, limit: 10_000)
        file.append("one")
        file.append("two")
        XCTAssertEqual(lines(url), ["one", "two"])
    }

    func testRollsOverPastTheLimitKeepingTheNewest() {
        let url = dir.appendingPathComponent("voice-trace.log")
        let previous = dir.appendingPathComponent("voice-trace.log.1")
        let file = TraceFile(url: url, limit: 100)
        for i in 0..<30 { file.append("line \(i)") }

        XCTAssertEqual(lines(url).last, "line 29")
        XCTAssertFalse(lines(previous).isEmpty, "the older lines go to .1")
        // Two files at most, each about the limit: bounded however long it runs.
        let size = { (u: URL) in (try? FileManager.default.attributesOfItem(atPath: u.path)[.size] as? Int) ?? 0 }
        XCTAssertLessThanOrEqual(size(url), 100 + 10)
        XCTAssertLessThanOrEqual(size(previous), 100 + 10)
        // Together they hold a contiguous run ending at the newest line.
        let all = lines(previous) + lines(url)
        let numbers = all.compactMap { Int($0.split(separator: " ").last ?? "") }
        XCTAssertEqual(numbers, Array((numbers.first ?? 0)...29))
    }
}
