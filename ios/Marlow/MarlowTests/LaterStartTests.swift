import Foundation
import Testing
@testable import Marlow

/// "Weekends and holidays" (docs/tasks/later-start.md): the wire, the wording,
/// and what the model does with an answer or a refusal.
@MainActor
struct LaterStartTests {
    private static let countries = [
        LaterStart.Country(code: "CA", name: "Canada", aboutURL: "https://example.test/ca", regions: [
            .init(code: "CA-AB", name: "Alberta", optional: ["Boxing Day", "Easter Monday"]),
        ]),
        LaterStart.Country(code: "US", name: "United States", aboutURL: "ftp://example.test", regions: [
            .init(code: "US-TX", name: "Texas", optional: ["A", "B", "C", "D", "E", "F", "G", "H"]),
        ]),
        LaterStart.Country(code: "GB", name: "United Kingdom", aboutURL: "https://example.test/gb", regions: [
            .init(code: "GB-ENG", name: "England", optional: []),
        ]),
    ]

    private func prefs(
        start: String? = "09:00", region: String? = "CA-AB", optional: Bool? = false
    ) -> Preferences {
        Preferences(
            face: nil, effort: nil, dayStart: "08:00", dayEnd: "23:00",
            lateStart: start, holidayRegion: region, optionalHolidays: optional
        )
    }

    @Test func theWireDecodesAndAnOlderBoxReadsAsNil() throws {
        let now = try JSONDecoder().decode(Preferences.self, from: Data(
            #"{"face": null, "effort": null, "late_start": "off", "holiday_region": "none", "optional_holidays": false}"#.utf8))
        #expect(now == Preferences(face: nil, effort: nil, lateStart: "off", holidayRegion: "none", optionalHolidays: false))
        let old = try JSONDecoder().decode(Preferences.self, from: Data(#"{"face": null, "effort": null}"#.utf8))
        #expect(old.lateStart == nil)
        let list = try JSONDecoder().decode(LaterStart.Countries.self, from: Data(#"""
        {"countries": [{"code": "CA", "name": "Canada", "about_url": "https://example.test/ca",
          "regions": [{"code": "CA-AB", "name": "Alberta", "optional": ["Boxing Day", "Easter Monday"]}]}]}
        """#.utf8))
        #expect(list.countries == [Self.countries[0]])
    }

    @Test func theRowSaysOffOrTheTime() {
        #expect(LaterStart.summary("off") == "Off")
        #expect(LaterStart.summary("21:30", locale: Locale(identifier: "en_GB")) == "21:30")
        #expect(LaterStart.summary("09:30", locale: Locale(identifier: "en_US")).hasPrefix("9:30"))
    }

    @Test func theHintNamesWhatOptionalAddsAndLinksToMore() {
        let hint = LaterStart.hint(Self.countries, region: "CA-AB")
        #expect(hint.text.hasPrefix("Optional holidays in Alberta: Boxing Day and Easter Monday."))
        #expect(hint.hasOptional)
        #expect(hint.linkLabel == "Read about holidays in Canada")
        #expect(hint.link == URL(string: "https://example.test/ca"))
    }

    @Test func aLongListIsCutAndOnlyHttpsIsALink() {
        let hint = LaterStart.hint(Self.countries, region: "US-TX")
        #expect(hint.text.hasPrefix("Optional holidays in Texas: A, B, C, D, E and 3 more."))
        #expect(hint.link == nil)
    }

    @Test func noOptionalDaysOrNoRegionMeansNoSwitch() {
        let england = LaterStart.hint(Self.countries, region: "GB-ENG")
        #expect(england.text == "England has bank holidays only, no optional ones.")
        #expect(!england.hasOptional)
        #expect(england.linkLabel == "Read about holidays in the United Kingdom")
        let none = LaterStart.hint(Self.countries, region: "none")
        #expect(none.text.contains("only weekends count"))
        #expect(none.link == nil)
        #expect(LaterStart.hint(Self.countries, region: "XX-YY") == none)
    }

    @Test func eachChangeSendsOnlyItselfAndShowsTheBoxsAnswer() async {
        let api = FakeLaterAPI(prefs(start: "off", region: "none"))
        let model = YourDayModel()
        await model.load(api: api, deviceToken: "t")
        #expect(model.times?.lateStart == "off")
        api.next = .success(prefs(region: "none"))
        await model.setLaterStart(.start("09:00"), api: api, deviceToken: "t")
        #expect(model.times?.lateStart == "09:00")
        api.next = .success(prefs())
        await model.setLaterStart(.region("CA-AB"), api: api, deviceToken: "t")
        #expect(model.times?.holidayRegion == "CA-AB")
        api.next = .success(prefs(optional: true))
        await model.setLaterStart(.optional(true), api: api, deviceToken: "t")
        #expect(model.times?.optionalHolidays == true)
        #expect(api.sent == [.start("09:00"), .region("CA-AB"), .optional(true)])
        // Already so: nothing to send.
        await model.setLaterStart(.optional(true), api: api, deviceToken: "t")
        #expect(api.sent.count == 3)
    }

    @Test func aRefusalPutsItBackAndSaysWhy() async {
        let api = FakeLaterAPI(prefs())
        let model = YourDayModel()
        await model.load(api: api, deviceToken: "t")
        api.next = .failure(APIError.server(status: 422, detail: "late_start_range"))
        await model.setLaterStart(.start("15:00"), api: api, deviceToken: "t")
        #expect(model.times?.lateStart == "09:00")
        #expect(model.message == "Choose a time between 5 am and 2 pm.")
        api.next = .failure(APIError.server(status: 422, detail: "bad_region"))
        await model.setLaterStart(.region("XX-YY"), api: api, deviceToken: "t")
        #expect(model.times?.holidayRegion == "CA-AB")
        #expect(model.message == "Couldn't save that setting.")
    }

    @Test func aBoxWithoutItHasNothingToSet() async {
        let api = FakeLaterAPI(prefs(start: nil, region: nil, optional: nil))
        let model = YourDayModel()
        await model.load(api: api, deviceToken: "t")
        await model.setLaterStart(.start("09:00"), api: api, deviceToken: "t")
        #expect(api.sent.isEmpty)
    }

    @Test func aMissingOrEmptyListIsAFailureAndARetryClearsIt() async {
        let api = FakeLaterAPI(prefs())
        let model = YourDayModel()
        api.list = .failure(URLError(.notConnectedToInternet))
        await model.loadHolidays(api: api, deviceToken: "t")
        #expect(model.countriesFailed)
        // A box whose holidays package is missing answers with none.
        api.list = .success([])
        await model.loadHolidays(api: api, deviceToken: "t")
        #expect(model.countriesFailed && model.countries == nil)
        api.list = .success(Self.countries)
        await model.loadHolidays(api: api, deviceToken: "t")
        #expect(model.countries == Self.countries && !model.countriesFailed)
    }
}

@MainActor
private final class FakeLaterAPI: YourDayAPI {
    private let initial: Preferences
    var next: Result<Preferences, Error> = .failure(URLError(.badServerResponse))
    var list: Result<[LaterStart.Country], Error> = .success([])
    private(set) var sent: [LaterStart.Change] = []

    init(_ initial: Preferences) { self.initial = initial }

    func preferences(deviceToken: String) async throws -> Preferences { initial }

    func setDay(
        start: String?, end: String?, checkinEveryHours: Int?, renudge: Bool?, deviceToken: String
    ) async throws -> Preferences { try next.get() }

    func setLaterStart(_ change: LaterStart.Change, deviceToken: String) async throws -> Preferences {
        sent.append(change)
        return try next.get()
    }

    func holidays(deviceToken: String) async throws -> [LaterStart.Country] { try list.get() }
}
