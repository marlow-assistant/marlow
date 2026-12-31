import SwiftUI

extension View {
    /// Caps the conversation at a width that is comfortable to read and
    /// centres it, for iPad (docs/tasks/ipad.md); a phone in portrait is
    /// narrower than the cap and unchanged. Goes on the content INSIDE a
    /// scroll view, never the scroll view, so a drag in the margin scrolls.
    func readableColumn() -> some View {
        frame(maxWidth: 720).frame(maxWidth: .infinity)
    }
}
