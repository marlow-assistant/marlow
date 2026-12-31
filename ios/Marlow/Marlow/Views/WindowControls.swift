import SwiftUI

extension View {
    /// Shifts a row in the window's top-left corner clear of the iPad's
    /// red/yellow/green window controls, and narrows it by the same amount so
    /// its trailing end stays put. Navigation bars do this by themselves; the
    /// chat header and voice mode draw their own top row, and the lightbulb
    /// sat under the controls (Mike, two apps side by side, 2026-12-30).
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
