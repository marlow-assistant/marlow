import Foundation
import Testing
@testable import Marlow

// MARK: - Fixtures

/// Saturday 2026-12-19 18:00 UTC, in UTC and en_GB so the strings are the
/// same on every machine.
private let utc: Calendar = {
    var c = Calendar(identifier: .gregorian)
    c.timeZone = TimeZone(identifier: "UTC")!
    c.locale = Locale(identifier: "en_GB")
    return c
}()

private func at(_ day: Int, _ hour: Int, _ minute: Int = 0) -> Date {
    utc.date(from: DateComponents(year: 2026, month: 12, day: day, hour: hour, minute: minute))!
}

private let now = at(19, 18, 0)

private func status(
    key: GarminStatus.Key = .ok,
    lastCheck: Date? = at(19, 17, 48),
    lastOk: Date? = at(19, 17, 48),
    newestActivity: GarminStatus.Day? = GarminStatus.Day(year: 2026, month: 12, day: 18),
    error: GarminStatus.SyncError? = nil,
    pausedUntil: Date? = nil,
    backfilling: Bool = false,
    backfillStarted: Date? = nil,
    stored: GarminStatus.Stored = GarminStatus.Stored(days: 12, activities: 5, months: 0)
) -> GarminStatus {
    GarminStatus(
        key: key, lastCheck: lastCheck, lastOk: lastOk, newestActivity: newestActivity,
        error: error, pausedUntil: pausedUntil, backfilling: backfilling,
        backfillStarted: backfillStarted, stored: stored
    )
}

private func decode(_ json: String) throws -> GarminStatus {
    try JSONDecoder().decode(GarminStatus.self, from: Data(json.utf8))
}

// MARK: - Decoding

struct GarminStatusDecodingTests {
    @Test func decodesTheFullShape() throws {
        let s = try decode("""
        {"key": "ok", "last_check": "2026-12-19T17:00:00+00:00", "last_ok": "2026-12-19T16:00:00+00:00",
         "newest_activity": "2026-12-18T07:05:00", "error": "rate_limited",
         "paused_until": "2026-12-20T07:00:00+00:00",
         "stored": {"days": 12, "activities": 5, "months": 2}}
        """)
        #expect(s.key == .ok)
        #expect(s.lastCheck == Date(timeIntervalSince1970: 1_797_699_600))
        #expect(s.lastOk == Date(timeIntervalSince1970: 1_797_696_000))
        #expect(s.newestActivity == GarminStatus.Day(year: 2026, month: 12, day: 18))
        #expect(s.error == .rateLimited)
        #expect(s.pausedUntil == Date(timeIntervalSince1970: 1_797_750_000))
        #expect(s.stored == GarminStatus.Stored(days: 12, activities: 5, months: 2))
    }

    @Test func aBackfillInProgressIsKeptAndAnythingButTrueIsNone() throws {
        #expect(try decode(#"{"key": "ok", "backfilling": true}"#).backfilling)
        #expect(!(try decode(#"{"key": "ok", "backfilling": "yes"}"#).backfilling))
        #expect(!(try decode(#"{"key": "ok"}"#).backfilling))
        let started = try decode(#"{"key": "ok", "backfilling": true, "backfill_started": "2026-12-19T17:00:00+00:00"}"#)
        #expect(started.backfillStarted == Date(timeIntervalSince1970: 1_797_699_600))
    }

    @Test func nullsAreNil() throws {
        let s = try decode("""
        {"key": "missing", "last_check": null, "last_ok": null, "newest_activity": null,
         "error": null, "paused_until": null, "stored": {"days": 0, "activities": 0, "months": 0}}
        """)
        #expect(s.key == .missing)
        #expect(s.lastCheck == nil)
        #expect(s.lastOk == nil)
        #expect(s.newestActivity == nil)
        #expect(s.error == nil)
        #expect(s.pausedUntil == nil)
        #expect(s.stored == GarminStatus.Stored(days: 0, activities: 0, months: 0))
    }

    @Test func aKeyOrErrorThisBuildDoesNotKnowDoesNotFailDecoding() throws {
        let s = try decode("""
        {"key": "expired_soon", "error": "teapot", "stored": {"days": 1, "activities": 1, "months": 0}}
        """)
        #expect(s.key == .unknown)
        #expect(s.error == nil)
    }

    @Test func fractionalSecondsAndOtherOffsetsParse() throws {
        let s = try decode("""
        {"key": "ok", "last_check": "2026-12-19T17:00:00.123456+00:00",
         "last_ok": "2026-12-19T19:00:00+02:00", "stored": {"days": 0, "activities": 0, "months": 0}}
        """)
        #expect(s.lastCheck != nil)
        #expect(s.lastOk == at(19, 17, 0))
    }

    @Test func anUnreadableTimestampIsNilNotAFailure() throws {
        let s = try decode("""
        {"key": "ok", "last_check": "yesterday-ish", "newest_activity": "soon",
         "stored": {"days": 0, "activities": 0, "months": 0}}
        """)
        #expect(s.lastCheck == nil)
        #expect(s.newestActivity == nil)
    }

    @Test func missingStoredCountsAreZero() throws {
        let s = try decode(#"{"key": "ok"}"#)
        #expect(s.stored == GarminStatus.Stored(days: 0, activities: 0, months: 0))
    }
}

// MARK: - Wording

struct GarminFormatTests {
    private func summary(_ s: GarminStatus) -> GarminFormat.Summary {
        GarminFormat.summary(s, now: now, calendar: utc)
    }

    @Test func connectedHasNoDetail() {
        let s = summary(status())
        #expect(s.headline == "Connected")
        #expect(s.detail == nil)
    }

    @Test func aRejectedKeySaysSoAndHowToFixIt() {
        let s = summary(status(key: .rejected))
        #expect(s.headline == "Garmin no longer accepts the key")
        #expect(s.detail == "Make a new key in Garmin Connect on the web (Settings, Personal API token) and add it on the Marlow server.")
    }

    @Test func aMissingKeyIsNotConnected() {
        let s = summary(status(key: .missing, lastCheck: nil, lastOk: nil, newestActivity: nil,
                               stored: .init(days: 0, activities: 0, months: 0)))
        #expect(s.headline == "Not connected")
        #expect(s.detail == "A Garmin Personal API key is added on the Marlow server. Marlow then checks Garmin every half hour during your day.")
    }

    @Test func aRateLimitSaysWhenCheckingResumesToday() {
        let s = summary(status(error: .rateLimited, pausedUntil: at(19, 21, 15)))
        #expect(s.headline == "Connected")
        #expect(s.detail == "Garmin asked Marlow to slow down. Checking resumes at 21:15.")
    }

    @Test func aRateLimitResumingTomorrowNamesTheDay() {
        let s = summary(status(error: .rateLimited, pausedUntil: at(20, 7, 0)))
        #expect(s.detail == "Garmin asked Marlow to slow down. Checking resumes at Sun 07:00.")
    }

    @Test func aRateLimitWithoutAResumeTimeStillSaysSomethingTrue() {
        let s = summary(status(error: .rateLimited, pausedUntil: nil))
        #expect(s.detail == "Garmin asked Marlow to slow down. Checking resumes soon.")
    }

    @Test func unavailableSaysItWillTryAgain() {
        let s = summary(status(error: .unavailable))
        #expect(s.headline == "Connected")
        #expect(s.detail == "Couldn't reach Garmin at the last check. Marlow tries again within half an hour.")
    }

    @Test func anErrorDoesNotOverrideARejectedOrMissingKey() {
        #expect(summary(status(key: .rejected, error: .unavailable)).headline == "Garmin no longer accepts the key")
        #expect(summary(status(key: .missing, error: .unavailable)).headline == "Not connected")
    }

    @Test func anUnknownKeyIsNeutral() {
        let s = summary(status(key: .unknown))
        #expect(s.headline == "Status unknown")
        #expect(s.detail == nil)
    }

    @Test func rowsReadLastCheckedNewestActivityAndStoredOneKindARow() {
        let s = summary(status())
        #expect(s.rows == [
            GarminFormat.Row(title: "Last checked", value: "12 min ago"),
            GarminFormat.Row(title: "Newest activity", value: "Fri 18 Dec"),
            GarminFormat.Row(title: "Daily health", value: "12 days"),
            GarminFormat.Row(title: "Recent workouts", value: "5"),
        ])
    }

    @Test func aNullValueOmitsItsRow() {
        let s = summary(status(lastCheck: nil, newestActivity: nil))
        #expect(s.rows.map(\.title) == ["Daily health", "Recent workouts"])
    }

    @Test func monthlySummariesAreAddedOnlyWhenThereAreSome() {
        let s = summary(status(stored: .init(days: 90, activities: 8, months: 19)))
        #expect(s.rows.suffix(3) == [
            GarminFormat.Row(title: "Daily health", value: "90 days"),
            GarminFormat.Row(title: "Recent workouts", value: "8"),
            GarminFormat.Row(title: "Monthly summaries", value: "19 months"),
        ])
    }

    @Test func oneOfEachIsSingular() {
        let s = summary(status(stored: .init(days: 1, activities: 1, months: 1)))
        #expect(s.rows.suffix(3).map(\.value) == ["1 day", "1", "1 month"])
    }

    @Test func nothingStoredSaysSo() {
        let s = summary(status(stored: .init(days: 0, activities: 0, months: 0)))
        #expect(s.rows.last == GarminFormat.Row(title: "Stored", value: "Nothing stored"))
        #expect(!s.rows.contains { $0.title == "Daily health" })
    }

    @Test func aBackfillSaysItIsSyncingOlderData() {
        #expect(summary(status(backfilling: true)).detail == "Syncing older data…")
        #expect(summary(status(backfilling: true)).busy)
        #expect(!summary(status()).busy)
    }

    @Test func aBackfillSaysHowLongItHasRun() {
        let s = summary(status(backfilling: true, backfillStarted: now.addingTimeInterval(-180)))
        #expect(s.detail == "Syncing older data, started 3 min ago")
        let fresh = summary(status(backfilling: true, backfillStarted: now.addingTimeInterval(-10)))
        #expect(fresh.detail == "Syncing older data, started just now")
    }

    @Test func aRateLimitPauseOutranksABackfill() {
        let s = summary(status(error: .rateLimited, backfilling: true))
        #expect(s.detail?.hasPrefix("Garmin asked Marlow to slow down.") == true)
        #expect(!s.busy)
    }

    @Test func theRetentionNoteSaysWhatHappensAfter90Days() {
        #expect(GarminFormat.retentionNote
                 == "Day-by-day detail is kept for 90 days, then turned into monthly summaries.")
    }

    @Test func aCheckInsideAMinuteIsJustNow() {
        let s = summary(status(lastCheck: now.addingTimeInterval(-20)))
        #expect(s.rows.first == GarminFormat.Row(title: "Last checked", value: "Just now"))
    }

    @Test func theNewestActivityDayIsTheLocalWallClockNotConverted() {
        // 23:30 local on the 18th stays the 18th, in a zone that would
        // convert it to the 19th, or to the 17th.
        for zone in ["Pacific/Auckland", "America/Los_Angeles"] {
            var cal = utc
            cal.timeZone = TimeZone(identifier: zone)!
            let s = GarminFormat.summary(status(newestActivity: .init(year: 2026, month: 12, day: 18)), now: now, calendar: cal)
            #expect(s.rows.contains(GarminFormat.Row(title: "Newest activity", value: "Fri 18 Dec")), "\(zone)")
        }
    }

    @Test func turnOffIsOfferedWhenThereIsAKeyOrStoredData() {
        #expect(summary(status(key: .ok, stored: .init(days: 0, activities: 0, months: 0))).canTurnOff)
        #expect(summary(status(key: .rejected, stored: .init(days: 0, activities: 0, months: 0))).canTurnOff)
        #expect(summary(status(key: .missing, stored: .init(days: 3, activities: 0, months: 0))).canTurnOff)
        #expect(summary(status(key: .missing, stored: .init(days: 0, activities: 0, months: 1))).canTurnOff)
        #expect(summary(status(key: .missing, stored: .init(days: 0, activities: 2, months: 0))).canTurnOff)
        #expect(!summary(status(key: .missing, stored: .init(days: 0, activities: 0, months: 0))).canTurnOff)
    }

    @Test func theConfirmationWording() {
        #expect(GarminFormat.turnOffButton == "Turn off and delete Garmin data")
        #expect(GarminFormat.confirmTitle == "Turn off Garmin?")
        #expect(GarminFormat.confirmMessage == "Marlow deletes the Garmin data it has stored and removes the key, so syncing stops. Adding Garmin again is done on the Marlow server.")
        #expect(GarminFormat.confirmAction == "Turn off and delete")
        #expect(GarminFormat.loadFailed == "Couldn't load Garmin status")
    }
}

// MARK: - The wire

@Suite(.serialized) // StubURLProtocol.handler is process-global
struct GarminAPIClientTests {
    private func makeClient() -> APIClient {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubURLProtocol.self]
        return APIClient(
            baseURL: URL(string: "https://marlow.example.ts.net:8443")!,
            session: URLSession(configuration: config)
        )
    }

    private static let body = """
    {"key": "ok", "last_check": "2026-12-19T17:00:00+00:00", "last_ok": "2026-12-19T17:00:00+00:00",
     "newest_activity": "2026-12-18T07:05:00", "error": null, "paused_until": null,
     "stored": {"days": 12, "activities": 5, "months": 0}}
    """

    @Test func statusIsAGetWithTheDeviceToken() async throws {
        StubURLProtocol.respond(json: Self.body)
        let s = try await makeClient().garminStatus(deviceToken: "tok")
        #expect(s?.key == .ok)
        #expect(s?.stored.days == 12)
        #expect(StubURLProtocol.lastRequest?.httpMethod == "GET")
        #expect(StubURLProtocol.lastRequest?.url?.path == "/v1/garmin")
        #expect(StubURLProtocol.lastRequest?.value(forHTTPHeaderField: "Authorization") == "Bearer tok")
    }

    @Test func anOlderServersFourOhFourIsNotAvailableNotAnError() async throws {
        StubURLProtocol.respond(json: #"{"detail": "Not Found"}"#, status: 404)
        let s = try await makeClient().garminStatus(deviceToken: "tok")
        #expect(s == nil)
    }

    @Test func otherFailuresStillThrow() async throws {
        StubURLProtocol.respond(json: #"{"detail": "down"}"#, status: 503)
        await #expect(throws: APIError.self) {
            _ = try await makeClient().garminStatus(deviceToken: "tok")
        }
    }

    @Test func turnOffIsADeleteAndAnswersTheNewStatus() async throws {
        StubURLProtocol.respond(json: """
        {"key": "missing", "last_check": null, "last_ok": null, "newest_activity": null,
         "error": null, "paused_until": null, "stored": {"days": 0, "activities": 0, "months": 0}}
        """)
        let s = try await makeClient().turnOffGarmin(deviceToken: "tok")
        #expect(s?.key == .missing)
        #expect(StubURLProtocol.lastRequest?.httpMethod == "DELETE")
        #expect(StubURLProtocol.lastRequest?.url?.path == "/v1/garmin")
        #expect(StubURLProtocol.lastRequest?.value(forHTTPHeaderField: "Authorization") == "Bearer tok")
    }

    @Test func turnOffOnAnOlderServerIsNotAvailable() async throws {
        StubURLProtocol.respond(json: #"{"detail": "Not Found"}"#, status: 404)
        let s = try await makeClient().turnOffGarmin(deviceToken: "tok")
        #expect(s == nil)
    }
}

// MARK: - The model behind the pane

@MainActor
struct GarminModelTests {
    private final class FakeAPI: GarminAPI {
        var status: Result<GarminStatus?, Error> = .success(nil)
        var turnOff: Result<GarminStatus?, Error> = .success(nil)
        var turnOffCalls = 0
        /// Answered in turn before `status`, for following a backfill.
        var sequence: [GarminStatus] = []
        var statusCalls = 0
        func garminStatus(deviceToken: String) async throws -> GarminStatus? {
            statusCalls += 1
            if !sequence.isEmpty { return sequence.removeFirst() }
            return try status.get()
        }
        func turnOffGarmin(deviceToken: String) async throws -> GarminStatus? {
            turnOffCalls += 1
            return try turnOff.get()
        }
    }

    private struct Boom: Error {}

    @Test func followingABackfillChecksAgainUntilItEnds() async {
        let api = FakeAPI()
        api.sequence = [status(backfilling: true), status(backfilling: true), status()]
        let model = GarminModel()
        await model.refresh(api: api, deviceToken: "t")
        await model.follow(api: api, deviceToken: "t", every: .milliseconds(1))
        #expect(api.statusCalls == 3)
        #expect(model.status?.backfilling == false)
    }

    @Test func theRowIsHiddenUntilTheBoxAnswers() async {
        let model = GarminModel()
        #expect(!model.showsRow)
    }

    @Test func aStatusShowsTheRow() async {
        let api = FakeAPI()
        api.status = .success(status())
        let model = GarminModel()
        await model.refresh(api: api, deviceToken: "t")
        #expect(model.showsRow)
        #expect(model.status?.key == .ok)
        #expect(!model.loadFailed)
    }

    @Test func aFourOhFourHidesTheRowAndShowsNoError() async {
        let api = FakeAPI()
        api.status = .success(nil)
        let model = GarminModel()
        await model.refresh(api: api, deviceToken: "t")
        #expect(!model.showsRow)
        #expect(!model.loadFailed)
    }

    @Test func anotherFailureKeepsTheRowAndSaysSoQuietly() async {
        let api = FakeAPI()
        api.status = .failure(Boom())
        let model = GarminModel()
        await model.refresh(api: api, deviceToken: "t")
        #expect(model.showsRow)
        #expect(model.status == nil)
        #expect(model.loadFailed)
    }

    @Test func aFailedRefreshKeepsWhatWasShown() async {
        let api = FakeAPI()
        api.status = .success(status())
        let model = GarminModel()
        await model.refresh(api: api, deviceToken: "t")
        api.status = .failure(Boom())
        await model.refresh(api: api, deviceToken: "t")
        #expect(model.status?.key == .ok)
        #expect(model.loadFailed)
    }

    @Test func turningOffShowsTheReturnedStatus() async {
        let api = FakeAPI()
        api.status = .success(status())
        api.turnOff = .success(status(key: .missing, lastCheck: nil, lastOk: nil, newestActivity: nil,
                                      stored: .init(days: 0, activities: 0, months: 0)))
        let model = GarminModel()
        await model.refresh(api: api, deviceToken: "t")
        await model.turnOff(api: api, deviceToken: "t")
        #expect(api.turnOffCalls == 1)
        #expect(model.status?.key == .missing)
        #expect(!model.turnOffFailed)
    }

    @Test func aFailedTurnOffKeepsTheStatusAndSaysSo() async {
        let api = FakeAPI()
        api.status = .success(status())
        api.turnOff = .failure(Boom())
        let model = GarminModel()
        await model.refresh(api: api, deviceToken: "t")
        await model.turnOff(api: api, deviceToken: "t")
        #expect(model.status?.key == .ok)
        #expect(model.turnOffFailed)
    }
}
