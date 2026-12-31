import SwiftUI

/// The chat's top row: Ideas and To-dos, Marlow's face (and name, given room),
/// Settings.
///
/// A standard toolbar, so the system draws the glass and keeps it clear of the
/// iPad's window controls. It replaced a header drawn by hand, which had to do
/// both itself (Mike, 2026-12-30, docs/tasks/ipad.md).
///
/// The face says whose conversation this is, and its glow says that Marlow is
/// working, from anywhere in the transcript. What it is doing is said at the
/// foot of the chat (`WorkingIndicator`), not here (Mike, 2026-12-22: it
/// belongs lower down, where the web had it). The model and effort were here
/// once too, and are in Settings (2026-10-12, Mike: low value).
///
/// Tapping the face opens what Marlow has done. Settings stays on the gear,
/// Mike's call, 2026-09-28.
struct ChatToolbar: ToolbarContent {
    /// A turn is in flight.
    let isWorking: Bool
    /// Off on a phone, where the name crowded Ideas and To-dos (Mike,
    /// 2026-12-31). The face alone still opens the panel.
    let showsName: Bool
    /// A spotlight is waiting, or an idea has arrived since the panel was last
    /// opened (`IdeaFormat.showsDot`). A dot, never a count.
    let ideasHaveNews: Bool
    /// Overdue to-dos plus suggestions waiting on an answer
    /// (`TodoFormat.badgeCount`); no badge at 0. A count, because how many is
    /// the point.
    let todosBadge: Int
    let onSettings: () -> Void
    let onAvatar: () -> Void
    let onIdeas: () -> Void
    let onTodos: () -> Void

    /// The bar doesn't grow with the text size, so what is in it stops growing
    /// too: the count was cut off by the glass, and the name would not fit
    /// beside the buttons in a narrow iPad window.
    private static let largestText = DynamicTypeSize.large

    /// The system's own toolbar buttons are this tall.
    private static let glassHeight: CGFloat = 44

    var body: some ToolbarContent {
        ToolbarItemGroup(placement: .topBarLeading) {
            Button(action: onIdeas) {
                Image(systemName: "lightbulb")
                    .overlay(alignment: .topTrailing) {
                        if ideasHaveNews {
                            Circle().fill(Color.accentColor).frame(width: 8, height: 8).offset(x: 4, y: -2)
                        }
                    }
                    .dynamicTypeSize(...Self.largestText)
            }
            .accessibilityLabel(ideasHaveNews ? "Ideas, new" : "Ideas")
            // Not `.badge`: that is always red, and this count is rarely urgent
            // (Mike, 2026-12-30).
            Button(action: onTodos) {
                Image(systemName: "checklist")
                    .overlay(alignment: .topTrailing) {
                        if todosBadge > 0 { CountBadge(count: todosBadge).offset(x: 5, y: -7) }
                    }
                    .dynamicTypeSize(...Self.largestText)
            }
            .accessibilityLabel(todosBadge > 0 ? "To-dos, \(todosBadge) need attention" : "To-dos")
        }
        ToolbarItem(placement: .principal) {
            Button(action: onAvatar) {
                HStack(spacing: 8) {
                    MarlowAvatar(size: Self.glassHeight)
                    if showsName { Text("Marlow").font(.headline).lineLimit(1).fixedSize() }
                }
                .padding(.trailing, showsName ? 16 : 0)
                .modifier(GlassCapsule())
                .overlay { WorkingGlow(isWorking: isWorking) }
                .contentShape(Capsule())
                .dynamicTypeSize(...Self.largestText)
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

private struct CountBadge: View {
    let count: Int

    var body: some View {
        Text(count > 99 ? "99+" : "\(count)")
            .font(.system(size: 10, weight: .bold))
            .monospacedDigit()
            .foregroundStyle(.white)
            .padding(.horizontal, 4)
            .frame(minWidth: 16, minHeight: 16)
            .background(Color.accentColor, in: Capsule())
            .fixedSize()
            .accessibilityHidden(true)
    }
}

/// The glass the system puts behind toolbar buttons, which it leaves off the
/// middle item. Messages pass right behind the name, so it needs some.
private struct GlassCapsule: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content.glassEffect(.regular.interactive(), in: .capsule)
        } else {
            content.background(.regularMaterial, in: Capsule())
        }
    }
}

/// Lets messages run to the top of the screen with only the buttons over them,
/// rather than under a blurred band with a visible lower edge (Mike,
/// 2026-12-30).
struct ClearTopEdge: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content.scrollEdgeEffectHidden(true, for: .top)
        } else {
            content
        }
    }
}

extension EnvironmentValues {
    /// The strip the clock and battery sit in: the safe area outside the
    /// navigation stack, before the toolbar adds its own height.
    @Entry var statusBarHeight: CGFloat = 0
}

/// A short fade behind the clock and battery, and nothing below them. With no
/// edge effect at all, message text ran straight through the clock.
struct StatusBarFade: View {
    @Environment(\.statusBarHeight) private var height

    var body: some View {
        LinearGradient(
            stops: [
                .init(color: Color(.systemBackground).opacity(0.97), location: 0),
                .init(color: Color(.systemBackground).opacity(0.9), location: 0.65),
                .init(color: Color(.systemBackground).opacity(0), location: 1),
            ],
            startPoint: .top, endPoint: .bottom
        )
        .frame(height: height)
        .ignoresSafeArea(edges: .top)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// The whole capsule breathes while a turn is running (Mike, 2026-12-30: a
/// ring round the avatar alone spilled over the capsule's edge). The line is
/// drawn inside the edge and only its soft glow falls outside. Static under
/// Reduce Motion, and paused while idle so an idle chat isn't redrawing.
private struct WorkingGlow: View {
    let isWorking: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30, paused: !isWorking || reduceMotion)) { context in
            let strength = isWorking ? strength(at: context.date) : 0
            ZStack {
                Capsule().stroke(Color.accentColor, lineWidth: 5).blur(radius: 5)
                Capsule().strokeBorder(Color.accentColor, lineWidth: 2)
            }
            .opacity(strength)
        }
        .animation(.easeInOut(duration: 0.25), value: isWorking)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    /// 0.35 → 1 → 0.35 over 1.8s.
    private func strength(at date: Date) -> Double {
        guard !reduceMotion else { return 1 }
        let phase = date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.8) / 1.8
        return 0.35 + 0.65 * (0.5 - 0.5 * cos(phase * 2 * .pi))
    }
}
