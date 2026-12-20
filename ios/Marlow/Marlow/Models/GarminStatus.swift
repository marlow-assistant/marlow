import Foundation

/// `GET /v1/garmin`: the facts about the Garmin sync, never wording
/// (docs/tasks/garmin-sync.md, "Both clients"). Decoding is tolerant like the
/// usage models: a key or error this build has no name for becomes `.unknown`
/// or nil, and an unreadable timestamp becomes nil, so a newer box can add a
/// state without the Settings row failing to load.
struct GarminStatus: Decodable, Equatable {
    enum Key: Equatable {
        case ok, missing, rejected
        /// A key the server sent that this build doesn't know.
        case unknown
    }

    enum SyncError: Equatable {
        case rateLimited, unavailable
    }

    /// A calendar day on the user's own wall clock. The server sends the
    /// newest activity's start as local time with no offset, so it is kept as
    /// the day it was, never as an instant that a zone could move.
    struct Day: Equatable {
        let year: Int
        let month: Int
        let day: Int
    }

    struct Stored: Equatable {
        let days: Int
        let activities: Int
        let months: Int

        var isEmpty: Bool { days == 0 && activities == 0 && months == 0 }
    }

    let key: Key
    let lastCheck: Date?
    let lastOk: Date?
    let newestActivity: Day?
    let error: SyncError?
    let pausedUntil: Date?
    /// `python -m server.garmin backfill` is running on the box.
    let backfilling: Bool
    /// When the backfill started; nil when none is running.
    let backfillStarted: Date?
    let stored: Stored

    init(
        key: Key, lastCheck: Date? = nil, lastOk: Date? = nil, newestActivity: Day? = nil,
        error: SyncError? = nil, pausedUntil: Date? = nil, backfilling: Bool = false, backfillStarted: Date? = nil,
        stored: Stored
    ) {
        self.key = key
        self.lastCheck = lastCheck
        self.lastOk = lastOk
        self.newestActivity = newestActivity
        self.error = error
        self.pausedUntil = pausedUntil
        self.backfilling = backfilling
        self.backfillStarted = backfillStarted
        self.stored = stored
    }

    private enum CodingKeys: String, CodingKey {
        case key, error, stored, backfilling
        case backfillStarted = "backfill_started"
        case lastCheck = "last_check"
        case lastOk = "last_ok"
        case newestActivity = "newest_activity"
        case pausedUntil = "paused_until"
    }

    private struct StoredWire: Decodable {
        let days: Int?
        let activities: Int?
        let months: Int?
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        switch try? c.decodeIfPresent(String.self, forKey: .key) {
        case "ok": key = .ok
        case "missing": key = .missing
        case "rejected": key = .rejected
        default: key = .unknown
        }
        switch try? c.decodeIfPresent(String.self, forKey: .error) {
        case "rate_limited": error = .rateLimited
        case "unavailable": error = .unavailable
        default: error = nil
        }
        lastCheck = Self.instant(try? c.decodeIfPresent(String.self, forKey: .lastCheck))
        lastOk = Self.instant(try? c.decodeIfPresent(String.self, forKey: .lastOk))
        pausedUntil = Self.instant(try? c.decodeIfPresent(String.self, forKey: .pausedUntil))
        newestActivity = Self.day(try? c.decodeIfPresent(String.self, forKey: .newestActivity))
        backfilling = (try? c.decodeIfPresent(Bool.self, forKey: .backfilling)) == true
        backfillStarted = backfilling
            ? Self.instant(try? c.decodeIfPresent(String.self, forKey: .backfillStarted)) : nil
        let wire = (try? c.decodeIfPresent(StoredWire.self, forKey: .stored)) ?? nil
        stored = Stored(days: wire?.days ?? 0, activities: wire?.activities ?? 0, months: wire?.months ?? 0)
    }

    /// ISO 8601 with an offset, with or without fractional seconds (Python
    /// writes microseconds when there are any).
    private static func instant(_ text: String??) -> Date? {
        guard let text = text ?? nil else { return nil }
        let plain = ISO8601DateFormatter()
        plain.formatOptions = [.withInternetDateTime]
        if let date = plain.date(from: text) { return date }
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return fractional.date(from: text)
    }

    /// The date part of "2026-12-18T07:05:00", as written: no zone is applied.
    private static func day(_ text: String??) -> Day? {
        guard let text = text ?? nil else { return nil }
        let parts = text.prefix(10).split(separator: "-", omittingEmptySubsequences: false)
        guard parts.count == 3, let y = Int(parts[0]), let m = Int(parts[1]), let d = Int(parts[2]),
              (1...12).contains(m), (1...31).contains(d)
        else { return nil }
        return Day(year: y, month: m, day: d)
    }
}
