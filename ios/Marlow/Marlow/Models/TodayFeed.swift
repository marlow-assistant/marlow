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
        let todos: Data?
        let ideas: Data?
    }

    let credential: SharedCredential.Reading
    let baseURL: URL
    let cacheFile: URL
    var fetch: @Sendable (URLRequest) async throws -> (Data, URLResponse)

    static var keptFile: URL {
        (FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: NotificationShared.appGroup)
            ?? FileManager.default.temporaryDirectory)
            .appendingPathComponent("today-widget.json")
    }

    func load() async -> State {
        let kept = (try? Data(contentsOf: cacheFile)).flatMap { try? JSONDecoder().decode(Kept.self, from: $0) }
        guard case .token(let token) = credential else {
            if credential == .unreadable { return state(kept) }
            forget()
            return .unpaired
        }
        async let todos = get("/v1/todos", token, as: TodosResponse.self)
        async let ideas = get("/v1/ideas", token, as: IdeasResponse.self)
        let answers = await (todos: todos, ideas: ideas)
        if answers.todos == .shutOut || answers.ideas == .shutOut {
            // Shut out from the box: a lost phone must stop showing the list.
            forget()
            return .unpaired
        }
        // Each on its own: no answer about ideas doesn't cost the to-dos.
        let now = Kept(todos: answers.todos.data ?? kept?.todos, ideas: answers.ideas.data ?? kept?.ideas)
        // Readable on a locked device once it has been unlocked since a
        // restart, as the token is: the Lock Screen widget needs it.
        try? JSONEncoder().encode(now).write(
            to: cacheFile, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication]
        )
        return state(now)
    }

    /// Without to-dos there is nothing to show: an empty list would claim there
    /// are none.
    private func state(_ kept: Kept?) -> State {
        let decoder = JSONDecoder()
        guard let todos = kept?.todos.flatMap({ try? decoder.decode(TodosResponse.self, from: $0) }) else {
            return .unreachable
        }
        let ideas = kept?.ideas.flatMap { try? decoder.decode(IdeasResponse.self, from: $0) }
        return .ready(TodayLists(todos: todos.todos, ideas: ideas?.ideas ?? []))
    }

    func forget() {
        try? FileManager.default.removeItem(at: cacheFile)
    }

    private enum Answer: Equatable {
        case fresh(Data)
        case shutOut
        case none

        var data: Data? {
            guard case .fresh(let data) = self else { return nil }
            return data
        }
    }

    private func get<T: Decodable>(_ path: String, _ token: String, as type: T.Type) async -> Answer {
        var request = URLRequest(url: baseURL.appendingPathComponent(path))
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        request.timeoutInterval = NotificationShared.requestTimeout
        guard let (data, response) = try? await fetch(request) else { return .none }
        switch (response as? HTTPURLResponse)?.statusCode {
        case 401: return .shutOut
        case 200 where (try? JSONDecoder().decode(type, from: data)) != nil: return .fresh(data)
        default: return .none
        }
    }
}

extension TodayFeed {
    /// The installed app's. Ephemeral, so the lists aren't also written to a
    /// URL cache nothing clears.
    static var paired: TodayFeed {
        let session = URLSession(configuration: .ephemeral)
        return TodayFeed(credential: SharedCredential.read(), baseURL: PairedHost.url(), cacheFile: keptFile) {
            try await session.data(for: $0)
        }
    }
}

/// Marlow's face in the widget's corner: a small round copy the app saves
/// (`save`), since only the app knows which face is chosen and a widget has no
/// memory to spare for the full portraits.
enum TodayFace {
    static let points: CGFloat = 26

    static var file: URL {
        TodayFeed.keptFile.deletingLastPathComponent().appendingPathComponent("today-face.png")
    }
}

/// Where a tap goes. iOS hands a widget's link to its own app directly, so the
/// scheme is not registered and nothing else can open it.
enum TodayLink {
    static let todos = URL(string: "marlow-today://todos")!
    static let ideas = URL(string: "marlow-today://ideas")!
}
