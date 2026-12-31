import SwiftUI

/// Files, photos, links and text dragged onto the chat from another app
/// (docs/tasks/ipad.md, part 3). A delegate rather than `.onDrop(isTargeted:)`,
/// which can't turn a drop away before it lands.
struct ChatDrop: DropDelegate {
    let isBlocked: Bool
    @Binding var isTargeted: Bool
    let receive: ([NSItemProvider]) -> Void

    func validateDrop(info: DropInfo) -> Bool { !isBlocked }

    func dropEntered(info: DropInfo) { isTargeted = !isBlocked }

    func dropExited(info: DropInfo) { isTargeted = false }

    func dropUpdated(info: DropInfo) -> DropProposal? {
        DropProposal(operation: isBlocked ? .forbidden : .copy)
    }

    func performDrop(info: DropInfo) -> Bool {
        isTargeted = false
        guard !isBlocked else { return false }
        receive(info.itemProviders(for: [.item]))
        return true
    }

    /// Dropped words go under whatever is typed, as shared ones do.
    static func joined(_ draft: String, _ words: String) -> String {
        let words = words.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !words.isEmpty else { return draft }
        return draft.isEmpty ? words : draft + "\n" + words
    }
}

/// Shown over the chat while something is held above it.
struct ChatDropCue: View {
    var body: some View {
        RoundedRectangle(cornerRadius: 20, style: .continuous)
            .fill(Color.accentColor.opacity(0.08))
            .strokeBorder(Color.accentColor, style: StrokeStyle(lineWidth: 2, dash: [8, 6]))
            .overlay {
                Label("Drop to add to your message", systemImage: "plus.circle.fill")
                    .font(.headline)
                    .padding(.horizontal, 18)
                    .padding(.vertical, 12)
                    .background(.regularMaterial, in: Capsule())
            }
            .padding(8)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }
}
