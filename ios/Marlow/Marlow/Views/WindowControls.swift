import SwiftUI

extension View {
    /// Shifts a row in the window's top-left corner clear of the iPad's
    /// red/yellow/green window controls, and narrows it by the same amount so
    /// its trailing end stays put. Toolbars do this by themselves; voice
    /// mode draws its own top row, so its X would sit under the controls.
    ///
    /// Does nothing full screen or on a phone, where there are no controls.
    /// Before iPadOS 26 there were none in this corner either.
    @ViewBuilder func clearOfWindowControls() -> some View {
        if #available(iOS 26.0, *) {
            containerCornerOffset(.leading, sizeToFit: true)
        } else {
            self
        }
    }
}
