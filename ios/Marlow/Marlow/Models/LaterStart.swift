import Foundation

/// "Weekends and holidays" under Your day (docs/tasks/later-start.md): the wire
/// shapes and the wording. The box decides which days count and sends the
/// names; web's half is `lib/dayFormat.ts`, and the words match.
enum LaterStart {
    static let off = "off"
    static let noRegion = "none"
    static let defaultTime = "09:00"
    static let footer =
        "On these days, Marlow's morning jobs, like your briefing, wait until the time you choose. Reminders still arrive on time."
    static let loadFailed = "Couldn't load the list of holidays."

    enum Change: Equatable {
        case start(String), region(String), optional(Bool)

        var body: [String: Any] {
            switch self {
            case .start(let value): ["late_start": value]
            case .region(let value): ["holiday_region": value]
            case .optional(let value): ["optional_holidays": value]
            }
        }
    }

    struct Countries: Decodable { let countries: [Country] }

    struct Country: Decodable, Equatable, Identifiable {
        let code: String
        let name: String
        let aboutURL: String
        let regions: [Region]
        var id: String { code }

        enum CodingKeys: String, CodingKey {
            case code, name, regions
            case aboutURL = "about_url"
        }
    }

    struct Region: Decodable, Equatable, Identifiable {
        let code: String
        let name: String
        let optional: [String]
        var id: String { code }
    }

    struct Hint: Equatable {
        var text = ""
        var hasOptional = false
        var linkLabel: String?
        var link: URL?
    }

    /// The row's value: "Off", or the time in the reader's own style.
    static func summary(_ lateStart: String, locale: Locale = .current) -> String {
        guard let date = YourDay.date(from: lateStart) else { return "Off" }
        return date.formatted(Date.FormatStyle(date: .omitted, time: .shortened, locale: locale))
    }

    /// What the chosen region means, in the words under the switch. The names
    /// are the box's (server/days_off.py), so the hint can't promise a day it
    /// doesn't act on.
    static func hint(_ countries: [Country], region: String) -> Hint {
        guard let country = countries.first(where: { $0.regions.contains { $0.code == region } }),
              let found = country.regions.first(where: { $0.code == region })
        else {
            return Hint(text: "Choose where you live to include holidays. Until then, only weekends count.")
        }
        let the = country.code == "CA" ? "Canada" : "the \(country.name)"
        // Opened as a link, so nothing but https.
        let link = URL(string: country.aboutURL).flatMap { $0.scheme == "https" ? $0 : nil }
        return Hint(
            text: found.optional.isEmpty
                ? "\(found.name) has bank holidays only, no optional ones."
                : "Optional holidays in \(found.name): \(nameList(found.optional)). "
                    + "Many people work these days, so they only count if you include them.",
            hasOptional: !found.optional.isEmpty,
            linkLabel: "Read about holidays in \(the)",
            link: link
        )
    }

    private static let hintNames = 6

    private static func nameList(_ names: [String]) -> String {
        var shown = names
        if names.count > hintNames {
            shown = Array(names.prefix(hintNames - 1)) + ["\(names.count - hintNames + 1) more"]
        }
        guard shown.count > 1, let last = shown.last else { return shown.first ?? "" }
        return shown.dropLast().joined(separator: ", ") + " and " + last
    }
}
