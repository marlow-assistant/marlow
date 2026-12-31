import Foundation
import Testing
import UIKit
@testable import Marlow

/// The Today widget (docs/tasks/ios-widgets.md): what it lists, when it redraws and
/// what it does when the box can't be reached.
struct TodayWidgetTests {
    private let calendar: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(identifier: "America/Toronto")!
        return c
    }()

    private func at(_ text: String) -> Date { TodoFormat.instant(text)! }
    /// Wednesday, 10:00 in Toronto.
    private var now: Date { at("2026-12-16T10:00:00-05:00") }

    private func todo(
        _ id: String, due: String? = nil, state: Todo.State = .open, snoozedUntil: Date? = nil
    ) -> Todo {
        Todo(id: id, title: id, due: due, state: state, source: "user", created: now, snoozedUntil: snoozedUntil)
    }

    // MARK: What it lists

    /// Due today or overdue comes first; each part keeps the user's order.
    @Test func whatsDueComesFirstThenTheUsersOrder() {
        let todos = [
            todo("a"), todo("tomorrow", due: "2026-12-17"), todo("today", due: "2026-12-16"),
            todo("overdue", due: "2026-12-14"), todo("tonight", due: "2026-12-16T18:00:00-05:00"),
        ]
        #expect(TodayFormat.todos(todos, now: now, calendar: calendar).map(\.id)
            == ["today", "overdue", "tonight", "a", "tomorrow"])
        #expect(TodayFormat.dueCount(todos, now: now, calendar: calendar) == 3)
    }

    @Test func onlyOpenItemsThatArentSnoozed() {
        let todos = [
            todo("done", state: .done), todo("suggested", state: .proposed),
            todo("asleep", due: "2026-12-16", snoozedUntil: at("2026-12-16T18:00:00-05:00")),
            todo("awake", snoozedUntil: at("2026-12-16T09:00:00-05:00")),
        ]
        #expect(TodayFormat.todos(todos, now: now, calendar: calendar).map(\.id) == ["awake"])
        #expect(TodayFormat.dueCount(todos, now: now, calendar: calendar) == 0)
    }

    @Test func theSpotlightIdeaElseTheFirstStillShown() {
        func idea(_ id: String, until: String? = nil, spotlight: Bool = false) -> Idea {
            Idea(id: id, section: "now", emoji: "x", title: id, plan: "", category: "c", until: until,
                 added: "2026-12-01", spotlight: spotlight)
        }
        #expect(TodayFormat.idea([idea("a"), idea("b", spotlight: true)], now: now, calendar: calendar)?.id == "b")
        #expect(TodayFormat.idea([idea("old", until: "2026-12-15"), idea("c")], now: now, calendar: calendar)?.id == "c")
        #expect(TodayFormat.idea([], now: now, calendar: calendar) == nil)
    }

    /// Nothing fetches at these moments, but the words change: "Today" turns
    /// into "Overdue", "Tomorrow" into "Today", and a snooze ends.
    @Test func itRedrawsWhenTheWordsChange() {
        let todos = [
            todo("tonight", due: "2026-12-16T18:00:00-05:00"), todo("past", due: "2026-12-16T08:00:00-05:00"),
            todo("next week", due: "2026-12-23T08:00:00-05:00"),
            todo("asleep", snoozedUntil: at("2026-12-16T14:00:00-05:00")),
        ]
        #expect(TodayFormat.redraws(todos, now: now, calendar: calendar) == [
            now, at("2026-12-16T14:00:01-05:00"), at("2026-12-16T18:00:01-05:00"), at("2026-12-17T00:00:00-05:00"),
        ])
    }

    /// The redraw for a to-do falling due has to draw it as overdue, not repeat
    /// what was there: at the exact second it is due, it isn't overdue yet.
    @Test func theRedrawWhenATodoFallsDueShowsItOverdue() {
        let tonight = todo("tonight", due: "2026-12-16T18:00:00-05:00")
        let redraw = TodayFormat.redraws([tonight], now: now, calendar: calendar)[1]
        #expect(TodoFormat.isOverdue(tonight, now: redraw, calendar: calendar))
    }

    // MARK: Fetching

    private let base = URL(string: "https://box.example:8443")!
    private func cacheFile() -> URL {
        FileManager.default.temporaryDirectory.appendingPathComponent("today-\(UUID().uuidString).json")
    }

    private func answer(_ request: URLRequest, status: Int = 200) -> (Data, URLResponse) {
        let body = request.url!.path == "/v1/todos"
            ? #"{"todos":[{"id":"t1","title":"Call","state":"open","source":"user","created":"2026-12-01T09:00:00+00:00"}]}"#
            : #"{"ideas":[{"id":"i1","section":"now","emoji":"x","title":"Idea","plan":"p","category":"c","added":"2026-12-01"}]}"#
        return (Data(body.utf8), HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: nil)!)
    }

    @Test func fetchesBothListsAsThePairedDevice() async {
        let feed = TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: cacheFile()) { request in
            #expect(request.value(forHTTPHeaderField: "Authorization") == "Bearer tok")
            #expect(request.url!.host == "box.example")
            return answer(request)
        }
        guard case .ready(let lists) = await feed.load() else { Issue.record("not ready"); return }
        #expect(lists.todos.map(\.id) == ["t1"])
        #expect(lists.ideas.map(\.id) == ["i1"])
    }

    @Test func outOfReachItShowsTheLastAnswer() async {
        let file = cacheFile()
        _ = await TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: file) { answer($0) }.load()
        let offline = TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: file) { _ in throw URLError(.timedOut) }
        guard case .ready(let lists) = await offline.load() else { Issue.record("not ready"); return }
        #expect(lists.todos.map(\.id) == ["t1"])

        let never = TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: cacheFile()) { _ in throw URLError(.timedOut) }
        #expect(await never.load() == .unreachable)
    }

    /// Signed out here, or shut out from the box: the kept answer goes too.
    @Test func anUnpairedDeviceShowsNothingItKept() async {
        for status in [nil, 401] as [Int?] {
            let file = cacheFile()
            _ = await TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: file) { answer($0) }.load()
            let feed = TodayFeed(credential: status == nil ? .missing : .token("tok"), baseURL: base, cacheFile: file) {
                answer($0, status: status ?? 200)
            }
            #expect(await feed.load() == .unpaired)
            #expect(!FileManager.default.fileExists(atPath: file.path))
        }
    }

    /// Before the first unlock after a restart the Keychain can't be read. That
    /// isn't signed out, so the kept answer stays.
    @Test func aLockedKeychainIsNotUnpaired() async {
        let file = cacheFile()
        let locked = { TodayFeed(credential: .unreadable, baseURL: base, cacheFile: file) { answer($0) } }
        #expect(await locked().load() == .unreachable)
        _ = await TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: file) { answer($0) }.load()
        guard case .ready(let lists) = await locked().load() else { Issue.record("not ready"); return }
        #expect(lists.todos.map(\.id) == ["t1"])
    }

    /// No answer about ideas doesn't cost the to-dos, or the ideas kept before.
    @Test func oneListFailingLeavesTheOther() async {
        let file = cacheFile()
        let ideasDown = { TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: file) {
            answer($0, status: $0.url!.path == "/v1/ideas" ? 500 : 200)
        } }
        #expect(await ideasDown().load().ids == [["t1"], []])
        _ = await TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: file) { answer($0) }.load()
        #expect(await ideasDown().load().ids == [["t1"], ["i1"]])

        // To-dos never seen: say so, not "Nothing on your list."
        let todosDown = TodayFeed(credential: .token("tok"), baseURL: base, cacheFile: cacheFile()) {
            answer($0, status: $0.url!.path == "/v1/todos" ? 500 : 200)
        }
        #expect(await todosDown.load() == .unreachable)
    }

    // MARK: The face

    /// The chosen one, round, and small enough for a widget.
    @MainActor @Test func theAppSavesTheChosenFaceForTheWidget() throws {
        let file = cacheFile()
        TodayFace.save(.with(id: 1), to: file)
        let first = try Data(contentsOf: file)
        #expect(UIImage(data: first)?.cgImage?.width == 78)
        TodayFace.save(.with(id: 4), to: file)
        #expect(try Data(contentsOf: file) != first)
    }

    // MARK: Tapping

    @Test func aTapOpensThePanel() {
        #expect(TodayLink.panel(for: TodayLink.todos) == .todos)
        #expect(TodayLink.panel(for: TodayLink.ideas) == .ideas)
        #expect(TodayLink.panel(for: URL(string: "https://example.com/todos")!) == nil)
    }
}

private extension TodayFeed.State {
    /// The to-dos' ids, then the ideas'. Nil when there are no lists.
    var ids: [[String]]? {
        guard case .ready(let lists) = self else { return nil }
        return [lists.todos.map(\.id), lists.ideas.map(\.id)]
    }
}
