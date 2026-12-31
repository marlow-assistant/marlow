import SwiftUI

/// The chat's top row as a standard toolbar: the system draws the glass, keeps
/// it clear of the iPad window controls and softens the messages passing
/// behind it (docs/tasks/ipad.md).
struct ChatToolbar: ToolbarContent {
    let isWorking: Bool
    let ideasHaveNews: Bool
    let todosBadge: Int
    let onSettings: () -> Void
    let onAvatar: () -> Void
    let onIdeas: () -> Void
    let onTodos: () -> Void

    var body: some ToolbarContent {
        ToolbarItemGroup(placement: .topBarLeading) {
            Button(action: onIdeas) {
                Image(systemName: "lightbulb")
                    .overlay(alignment: .topTrailing) {
                        if ideasHaveNews {
                            Circle().fill(Color.accentColor).frame(width: 8, height: 8).offset(x: 4, y: -2)
                        }
                    }
            }
            .accessibilityLabel(ideasHaveNews ? "Ideas, new" : "Ideas")
            Button(action: onTodos) { Image(systemName: "checklist") }
                .badge(todosBadge)
                .accessibilityLabel(todosBadge > 0 ? "To-dos, \(todosBadge) need attention" : "To-dos")
        }
        ToolbarItem(placement: .principal) {
            Button(action: onAvatar) {
                HStack(spacing: 8) {
                    MarlowAvatar(size: 34)
                        .overlay {
                            WorkingRing(isWorking: isWorking)
                        }
                    Text("Marlow").font(.headline)
                }
            }
            .buttonStyle(.plain)
            .accessibilityLabel(isWorking ? "Marlow is working. Recent activity" : "Marlow. Recent activity")
        }
        ToolbarItem(placement: .topBarTrailing) {
            Button(action: onSettings) { Image(systemName: "gearshape") }
                .accessibilityLabel("Settings")
        }
    }
}

/// The slow breath round the avatar while a turn is running. Static under
/// Reduce Motion, and paused while idle so an idle chat isn't redrawing.
private struct WorkingRing: View {
    let isWorking: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30, paused: !isWorking || reduceMotion)) { context in
            Circle()
                .stroke(Color.accentColor, lineWidth: 2)
                .padding(-3)
                .opacity(isWorking ? opacity(at: context.date) : 0)
        }
    }

    private func opacity(at date: Date) -> Double {
        guard !reduceMotion else { return 1 }
        let phase = date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.8) / 1.8
        return 0.35 + 0.65 * (0.5 - 0.5 * cos(phase * 2 * .pi))
    }
}
