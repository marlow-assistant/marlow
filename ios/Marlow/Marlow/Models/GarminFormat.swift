import Foundation

/// Every word behind the Garmin row and pane in Settings
/// (docs/tasks/garmin-sync.md, "Both clients"). The server sends keys, error
/// kinds, instants and counts; this is where they become sentences, so a
/// wording tweak never needs a box deploy.
///
/// Times are read in the calendar's zone and locale, which default to the
/// phone's. `now` and `calendar` are parameters, like `UsageFormat`'s, so
/// tests pin them.
enum GarminFormat {
    static let turnOffButton = "Turn off and delete Garmin data"
    static let confirmTitle = "Turn off Garmin?"
    static let confirmMessage =
        "Marlow deletes the Garmin data it has stored and removes the key, so syncing stops. "
        + "Adding Garmin again is done on the Marlow server."
    static let confirmAction = "Turn off and delete"
    static let loadFailed = "Couldn't load Garmin status"
    static let turnOffFailed = "Couldn't turn off Garmin. Try again when Marlow is reachable."

    struct Row: Equatable {
        let title: String
        let value: String
    }

    struct Summary: Equatable {
        /// The value of the Settings row, and the pane's first line.
        let headline: String
        let detail: String?
        let rows: [Row]
        /// Whether there is anything to turn off: a key, or stored data.
        let canTurnOff: Bool
    }

    static func summary(_ status: GarminStatus, now: Date = Date(), calendar: Calendar = .current) -> Summary {
        var rows: [Row] = []
        if let lastCheck = status.lastCheck {
            rows.append(Row(title: "Last checked", value: relative(lastCheck, now: now, calendar: calendar)))
        }
        if let day = status.newestActivity, let text = dayText(day, calendar: calendar) {
            rows.append(Row(title: "Newest activity", value: text))
        }
        rows.append(Row(title: "Stored", value: storedText(status.stored)))
        return Summary(
            headline: headline(status.key),
            detail: detail(status, now: now, calendar: calendar),
            rows: rows,
            canTurnOff: status.key == .ok || status.key == .rejected || !status.stored.isEmpty
        )
    }

    private static func headline(_ key: GarminStatus.Key) -> String {
        switch key {
        case .ok: return "Connected"
        case .rejected: return "Garmin no longer accepts the key"
        case .missing: return "Not connected"
        case .unknown: return "Status unknown"
        }
    }

    /// An error only matters while the key works: a rejected or missing key
    /// already says why nothing is syncing.
    private static func detail(_ status: GarminStatus, now: Date, calendar: Calendar) -> String? {
        switch status.key {
        case .rejected:
            return "Make a new key in Garmin Connect on the web (Settings, Personal API token) "
                + "and add it on the Marlow server."
        case .missing:
            return "A Garmin Personal API key is added on the Marlow server. "
                + "Marlow then checks Garmin hourly during your day."
        case .unknown:
            return nil
        case .ok:
            switch status.error {
            case .rateLimited:
                let when = status.pausedUntil.map {
                    "at " + UsageFormat.dayTime($0, now: now, calendar: calendar)
                } ?? "soon"
                return "Garmin asked Marlow to slow down. Checking resumes \(when)."
            case .unavailable:
                return "Couldn't reach Garmin at the last check. Marlow tries again within the hour."
            case nil:
                return nil
            }
        }
    }

    /// "12 min. ago"; "Just now" inside a minute, because the relative
    /// formatter says "in 0 seconds" for those.
    private static func relative(_ date: Date, now: Date, calendar: Calendar) -> String {
        if abs(now.timeIntervalSince(date)) < 60 { return "Just now" }
        let formatter = RelativeDateTimeFormatter()
        formatter.locale = calendar.locale ?? .current
        formatter.calendar = calendar
        formatter.unitsStyle = .abbreviated
        return formatter.localizedString(for: date, relativeTo: now)
    }

    /// "Fri 18 Dec". The date is built in the same calendar it is printed in,
    /// so no zone ever moves it to another day.
    private static func dayText(_ day: GarminStatus.Day, calendar: Calendar) -> String? {
        guard let date = calendar.date(from: DateComponents(year: day.year, month: day.month, day: day.day, hour: 12))
        else { return nil }
        let formatter = DateFormatter()
        formatter.calendar = calendar
        formatter.timeZone = calendar.timeZone
        formatter.locale = calendar.locale ?? .current
        formatter.setLocalizedDateFormatFromTemplate("EEEdMMM")
        return formatter.string(from: date).replacingOccurrences(of: ",", with: "")
    }

    /// "12 days, 5 activities", with ", 3 months" only when there are some.
    private static func storedText(_ stored: GarminStatus.Stored) -> String {
        if stored.isEmpty { return "Nothing stored" }
        var parts = [count(stored.days, "day"), count(stored.activities, "activity", plural: "activities")]
        if stored.months > 0 { parts.append(count(stored.months, "month")) }
        return parts.joined(separator: ", ")
    }

    private static func count(_ n: Int, _ one: String, plural: String? = nil) -> String {
        "\(n) " + (n == 1 ? one : (plural ?? one + "s"))
    }
}
