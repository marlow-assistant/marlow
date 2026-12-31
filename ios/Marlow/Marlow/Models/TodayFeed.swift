import Foundation

// The Today widget's data and rules (docs/tasks/ios-widgets.md). Compiled into the
// widget as well as the app, where the tests reach it (project.yml).

/// What the widget picks from the lists. The words are `TodoFormat`'s.
enum TodayFormat {
    /// Due today or overdue first, the rest after. Each part keeps the order
    /// Mike put the list in.
    static func todos(_ todos: [Todo], now: Date, calendar: Calendar) -> [Todo] {
        let waiting = todos.filter { $0.state == .open && ($0.snoozedUntil ?? .distantPast) <= now }
        return waiting.filter { isDue($0, now: now, calendar: calendar) }
            + waiting.filter { !isDue($0, now: now, calendar: calendar) }
    }

    static func dueCount(_ todos: [Todo], now: Date, calendar: Calendar) -> Int {
        self.todos(todos, now: now, calendar: calendar).count { isDue($0, now: now, calendar: calendar) }
    }

    private static func isDue(_ todo: Todo, now: Date, calendar: Calendar) -> Bool {
        guard let due = TodoFormat.due(todo.due, calendar: calendar) else { return false }
        return due.start < tomorrow(after: now, calendar: calendar)
    }

    static func idea(_ ideas: [Idea], now: Date, calendar: Calendar) -> Idea? {
        IdeaFormat.spotlight(ideas, today: now, calendar: calendar)
            ?? IdeaFormat.sections(ideas, today: now, calendar: calendar).first?.ideas.first
    }

    /// When to draw again without fetching, up to midnight: "Tomorrow" becomes
    /// "Today", a timed to-do goes overdue, a snooze ends.
    static func redraws(_ todos: [Todo], now: Date, calendar: Calendar) -> [Date] {
        let midnight = tomorrow(after: now, calendar: calendar)
        let changes = todos.filter { $0.state == .open }.flatMap { todo in
            [TodoFormat.due(todo.due, calendar: calendar)?.start, todo.snoozedUntil].compactMap { $0 }
                // A second late: at its due time a to-do isn't overdue yet, and
                // the redraw showed no change (simulator, 2026-12-31).
                .map { $0.addingTimeInterval(1) }
        }
        return [now] + Set(changes.filter { $0 > now && $0 < midnight }).sorted() + [midnight]
    }

    private static func tomorrow(after now: Date, calendar: Calendar) -> Date {
        calendar.date(byAdding: .day, value: 1, to: calendar.startOfDay(for: now)) ?? now.addingTimeInterval(86400)
    }
}

struct TodayLists: Equatable {
    let todos: [Todo]
    let ideas: [Idea]
}

/// Fetches the lists as the paired device, like the share sheet: its own
/// process, with the shared copy of the token. The last answer is kept in the
/// App Group for when the box is out of reach (Tailscale off).
struct TodayFeed {
    enum State: Equatable {
        case unpaired
        case unreachable
        case ready(TodayLists)
    }

    private struct Kept: Codable {
        let todos: Data
        let ideas: Data
    }

    let token: String?
    let baseURL: URL
    let cacheFile: URL
    var fetch: @Sendable (URLRequest) async throws -> (Data, URLResponse)

    static var keptFile: URL {
        (FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: NotificationShared.appGroup)
            ?? FileManager.default.temporaryDirectory)
            .appendingPathComponent("today-widget.json")
    }

    func load() async -> State {
        guard token != nil else {
            forget()
            return .unpaired
        }
        do {
            async let todos = get("/v1/todos")
            async let ideas = get("/v1/ideas")
            let fresh = try await Kept(todos: todos, ideas: ideas)
            let lists = try decoded(fresh)
            // Readable on a locked device once it has been unlocked since a
            // restart, as the token is: the Lock Screen widget needs it.
            try? JSONEncoder().encode(fresh).write(
                to: cacheFile, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication]
            )
            return .ready(lists)
        } catch let error as URLError where error.code == .userAuthenticationRequired {
            // Shut out from the box: a lost phone must stop showing the list.
            forget()
            return .unpaired
        } catch {
            guard let data = try? Data(contentsOf: cacheFile),
                  let kept = try? JSONDecoder().decode(Kept.self, from: data),
                  let lists = try? decoded(kept)
            else { return .unreachable }
            return .ready(lists)
        }
    }

    func forget() {
        try? FileManager.default.removeItem(at: cacheFile)
    }

    private func decoded(_ kept: Kept) throws -> TodayLists {
        let decoder = JSONDecoder()
        return TodayLists(
            todos: try decoder.decode(TodosResponse.self, from: kept.todos).todos,
            ideas: try decoder.decode(IdeasResponse.self, from: kept.ideas).ideas
        )
    }

    private func get(_ path: String) async throws -> Data {
        var request = URLRequest(url: baseURL.appendingPathComponent(path))
        request.setValue("Bearer \(token ?? "")", forHTTPHeaderField: "Authorization")
        request.timeoutInterval = NotificationShared.requestTimeout
        let (data, response) = try await fetch(request)
        switch (response as? HTTPURLResponse)?.statusCode {
        case 200: return data
        case 401: throw URLError(.userAuthenticationRequired)
        default: throw URLError(.badServerResponse)
        }
    }
}

extension TodayFeed {
    /// The installed app's. Ephemeral, so the lists aren't also written to a
    /// URL cache nothing clears.
    static var paired: TodayFeed {
        let session = URLSession(configuration: .ephemeral)
        return TodayFeed(token: SharedCredential.load(), baseURL: PairedHost.url(), cacheFile: keptFile) {
            try await session.data(for: $0)
        }
    }
}

/// Where a tap goes. iOS hands a widget's link to its own app directly, so the
/// scheme is not registered and nothing else can open it.
enum TodayLink {
    static let todos = URL(string: "marlow-today://todos")!
    static let ideas = URL(string: "marlow-today://ideas")!
}
