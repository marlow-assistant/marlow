import Foundation

// The to-do and idea lists, apart from the other API models because the Today
// widget compiles this file too (project.yml).

// MARK: - Ideas (docs/tasks/ideas-panel.md)

/// One open idea from `GET /v1/ideas`. Facts only: the grouping, the expiry
/// and the wording are `IdeaFormat`'s. Dates are the server's bare
/// `YYYY-MM-DD` strings, left as sent. `section` stays a string so a value this
/// build doesn't know decodes (and is dropped by `IdeaFormat`) rather than
/// failing the list.
struct Idea: Decodable, Equatable, Identifiable {
    let id: String
    let section: String
    let emoji: String
    let title: String
    let plan: String
    let category: String
    /// What grounded it; the server requires it for `now` ideas only.
    let source: String?
    /// The last day the idea is any use.
    let until: String?
    let added: String
    /// At most one idea at a time is the spotlight.
    let spotlight: Bool

    init(
        id: String, section: String, emoji: String, title: String, plan: String, category: String,
        source: String? = nil, until: String? = nil, added: String, spotlight: Bool = false
    ) {
        self.id = id
        self.section = section
        self.emoji = emoji
        self.title = title
        self.plan = plan
        self.category = category
        self.source = source
        self.until = until
        self.added = added
        self.spotlight = spotlight
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        section = try c.decode(String.self, forKey: .section)
        emoji = try c.decode(String.self, forKey: .emoji)
        title = try c.decode(String.self, forKey: .title)
        plan = try c.decode(String.self, forKey: .plan)
        category = try c.decode(String.self, forKey: .category)
        source = try c.decodeIfPresent(String.self, forKey: .source)
        until = try c.decodeIfPresent(String.self, forKey: .until)
        added = try c.decode(String.self, forKey: .added)
        // Always a bool from the server; a missing one reads as "not".
        spotlight = try c.decodeIfPresent(Bool.self, forKey: .spotlight) ?? false
    }

    enum CodingKeys: String, CodingKey {
        case id, section, emoji, title, plan, category, source, until, added, spotlight
    }
}

/// `GET /v1/ideas`. A malformed idea drops alone: a panel missing one card
/// beats an empty one for the sake of an odd field.
struct IdeasResponse: Decodable {
    let ideas: [Idea]

    enum CodingKeys: String, CodingKey { case ideas }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        ideas = try c.decode([Lossy<Idea>].self, forKey: .ideas).compactMap(\.value)
    }
}

// MARK: - To-dos (docs/tasks/todos-and-reminders.md, part 2)

/// One item from `GET /v1/todos` or a tap's answer. Facts only: the grouping,
/// sort, overdue and every word on screen are `TodoFormat`'s. `due` stays the
/// server's text (a bare `YYYY-MM-DD` day, or an ISO instant with an offset)
/// because what it means depends on the phone's calendar and zone; the
/// instants are parsed here. An item this build can't read (a state it doesn't
/// know, no `created`) fails to decode and `TodosResponse` drops it alone.
struct Todo: Decodable, Equatable, Identifiable {
    /// `dropped` is never in the list, but a drop's answer carries it.
    enum State: String, Decodable {
        case open, proposed, done, dropped
    }

    let id: String
    let title: String
    let notes: String?
    let due: String?
    let state: State
    /// `user` or `inferred`.
    let source: String
    let created: Date
    let closed: Date?
    /// Only on an open item.
    let snoozedUntil: Date?

    init(
        id: String, title: String, notes: String? = nil, due: String? = nil, state: State, source: String,
        created: Date, closed: Date? = nil, snoozedUntil: Date? = nil
    ) {
        self.id = id
        self.title = title
        self.notes = notes
        self.due = due
        self.state = state
        self.source = source
        self.created = created
        self.closed = closed
        self.snoozedUntil = snoozedUntil
    }

    enum CodingKeys: String, CodingKey {
        case id, title, notes, due, state, source, created, closed
        case snoozedUntil = "snoozed_until"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        title = try c.decode(String.self, forKey: .title)
        notes = try c.decodeIfPresent(String.self, forKey: .notes)
        due = try c.decodeIfPresent(String.self, forKey: .due)
        state = try c.decode(State.self, forKey: .state)
        source = try c.decodeIfPresent(String.self, forKey: .source) ?? "user"
        let createdText = try c.decode(String.self, forKey: .created)
        guard let createdAt = TodoFormat.instant(createdText) else {
            throw DecodingError.dataCorruptedError(
                forKey: .created, in: c, debugDescription: "not an ISO instant: \(createdText)"
            )
        }
        created = createdAt
        // A bad value reads as absent: neither is worth losing the item over.
        closed = ((try? c.decodeIfPresent(String.self, forKey: .closed)) ?? nil).flatMap(TodoFormat.instant)
        snoozedUntil = ((try? c.decodeIfPresent(String.self, forKey: .snoozedUntil)) ?? nil).flatMap(TodoFormat.instant)
    }
}

/// `GET /v1/todos`, flat and in list order. A malformed item drops alone.
struct TodosResponse: Decodable {
    let todos: [Todo]

    enum CodingKeys: String, CodingKey { case todos }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        todos = try c.decode([Lossy<Todo>].self, forKey: .todos).compactMap(\.value)
    }
}

/// Decodes to nil instead of throwing, so one bad entry of a dictionary drops
/// alone.
struct Lossy<T: Decodable>: Decodable {
    let value: T?
    init(from decoder: Decoder) throws { value = try? T(from: decoder) }
}
