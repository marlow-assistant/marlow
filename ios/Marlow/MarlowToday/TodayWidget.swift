import SwiftUI
import WidgetKit

/// The next to-dos and Marlow's top idea (docs/tasks/ios-widgets.md). What it lists
/// and how it fetches are in `TodayFeed.swift`; this is the drawing.
@main
struct TodayWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "today", provider: TodayProvider()) { entry in
            TodayView(entry: entry).containerBackground(.background, for: .widget)
        }
        .configurationDisplayName("Today")
        .description("Your next to-dos and Marlow's top idea.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge, .accessoryCircular])
    }
}

struct TodayEntry: TimelineEntry {
    let date: Date
    let state: TodayFeed.State
}

struct TodayProvider: TimelineProvider {
    func placeholder(in context: Context) -> TodayEntry { .sample }

    func getSnapshot(in context: Context, completion: @escaping (TodayEntry) -> Void) {
        // The widget gallery: made-up items, not a fetch.
        guard !context.isPreview else { return completion(.sample) }
        Task { completion(TodayEntry(date: Date(), state: await TodayFeed.paired.load())) }
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<TodayEntry>) -> Void) {
        Task {
            let state = await TodayFeed.paired.load()
            let now = Date()
            var dates = [now]
            if case .ready(let lists) = state {
                dates = TodayFormat.redraws(lists.todos, now: now, calendar: .current)
            }
            // iOS decides when, within a daily allowance. The app asks for one
            // as it leaves the screen.
            completion(Timeline(
                entries: dates.map { TodayEntry(date: $0, state: state) },
                policy: .after(now.addingTimeInterval(30 * 60))
            ))
        }
    }
}

struct TodayView: View {
    let entry: TodayEntry
    @Environment(\.widgetFamily) private var family

    var body: some View {
        switch entry.state {
        case .ready(let lists):
            if family == .accessoryCircular {
                DueCount(count: TodayFormat.dueCount(lists.todos, now: entry.date, calendar: .current))
            } else {
                ListsView(lists: lists, now: entry.date)
            }
        case .unpaired: message("Open Marlow and pair first.")
        case .unreachable: message("Couldn't reach Marlow.")
        }
    }

    @ViewBuilder private func message(_ text: String) -> some View {
        if family == .accessoryCircular {
            Image(systemName: "checklist").accessibilityLabel(text)
        } else {
            Text(text).font(.subheadline).foregroundStyle(.secondary).multilineTextAlignment(.center)
        }
    }
}

/// The Lock Screen gets a number and no titles: anyone can read it there.
private struct DueCount: View {
    let count: Int

    var body: some View {
        ZStack {
            AccessoryWidgetBackground()
            VStack(spacing: 0) {
                Image(systemName: "checklist").font(.caption)
                Text("\(count)").font(.title2.weight(.semibold))
            }
        }
        .widgetURL(TodayLink.todos)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(count == 1 ? "1 to-do due today" : "\(count) to-dos due today")
    }
}

private struct ListsView: View {
    let lists: TodayLists
    let now: Date
    @Environment(\.widgetFamily) private var family

    private var todos: [Todo] { TodayFormat.todos(lists.todos, now: now, calendar: .current) }

    var body: some View {
        Group {
            switch family {
            case .systemMedium:
                HStack(alignment: .top, spacing: 16) {
                    fitting(3) { list($0) }
                    if let idea { ideaCard(idea, lines: 4) }
                }
            case .systemLarge:
                fitting(6) { limit in
                    VStack(alignment: .leading, spacing: 12) {
                        list(limit)
                        if let idea {
                            Divider()
                            ideaCard(idea, lines: 2)
                        }
                    }
                }
            default:
                fitting(3) { list($0) }
            }
        }
        .widgetURL(TodayLink.todos)
    }

    /// As many to-dos as there is height for: that depends on the device, on
    /// how many have a due line, and on the text size.
    private func fitting(_ most: Int, @ViewBuilder _ content: @escaping (Int) -> some View) -> some View {
        ViewThatFits(in: .vertical) {
            ForEach((1...most).reversed(), id: \.self) { content($0) }
        }
    }

    private var idea: Idea? { TodayFormat.idea(lists.ideas, now: now, calendar: .current) }

    private func list(_ limit: Int) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 6) {
                Text("To do").font(.headline)
                if todos.count > limit {
                    Text("\(todos.count)").font(.subheadline).foregroundStyle(.secondary)
                        .accessibilityLabel("\(todos.count) to-dos")
                }
                Spacer(minLength: 0)
                // Beside an idea, the idea is what has the widget's corner.
                if family != .systemMedium || idea == nil { FaceMark() }
            }
            if todos.isEmpty {
                Text("Nothing on your list.").font(.subheadline).foregroundStyle(.secondary)
            }
            ForEach(todos.prefix(limit)) { todo in
                VStack(alignment: .leading, spacing: 0) {
                    Text(todo.title).font(.subheadline).lineLimit(1).privacySensitive()
                    if let due = TodoFormat.dueLine(todo, now: now, calendar: .current) {
                        Text(due).font(.caption).lineLimit(1)
                            .foregroundStyle(
                                TodoFormat.isOverdue(todo, now: now, calendar: .current)
                                    ? AnyShapeStyle(.red) : AnyShapeStyle(.secondary)
                            )
                    }
                }
                .accessibilityElement(children: .combine)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func ideaCard(_ idea: Idea, lines: Int) -> some View {
        Link(destination: TodayLink.ideas) {
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text("Idea").font(.headline)
                    Spacer(minLength: 0)
                    if family == .systemMedium { FaceMark() }
                }
                Text("\(idea.emoji) \(idea.title)").font(.subheadline).lineLimit(lines).privacySensitive()
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

/// Whose widget this is: an iPad doesn't print the app's name under it. No name
/// here, because an iPhone does.
private struct FaceMark: View {
    var body: some View {
        if let face = UIImage(contentsOfFile: TodayFace.file.path) {
            Image(uiImage: face)
                .resizable()
                // Its own colours on a tinted Home Screen too: as one flat
                // tint it is a plain disc.
                .widgetAccentedRenderingMode(.fullColor)
                .frame(width: TodayFace.points, height: TodayFace.points)
                .overlay(Circle().strokeBorder(.primary.opacity(0.2), lineWidth: 0.5))
                // Taller than the heading beside it, but costs the list no room.
                .padding(.vertical, -4)
                .accessibilityHidden(true)
        }
    }
}

private extension TodayEntry {
    /// Made up, for the widget gallery.
    static var sample: TodayEntry {
        let now = Date()
        func todo(_ title: String, due: String? = nil) -> Todo {
            Todo(id: title, title: title, due: due, state: .open, source: "user", created: now)
        }
        let evening = Calendar.current.date(bySettingHour: 23, minute: 0, second: 0, of: now) ?? now
        return TodayEntry(date: now, state: .ready(TodayLists(
            todos: [
                todo("Call the dentist", due: TodoFormat.wireInstant(evening, timeZone: .current)),
                todo("Renew the library books"), todo("Book the car in"), todo("Water the plants"),
            ],
            ideas: [Idea(
                id: "sample", section: "standing", emoji: "\u{1F4C5}", title: "Plan the week ahead with you",
                plan: "", category: "", added: ""
            )]
        )))
    }
}
