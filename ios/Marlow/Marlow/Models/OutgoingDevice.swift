import UIKit

/// What a message is sent from (docs/tasks/device-context.md), so Marlow can say
/// where to tap on this device. A broad kind only: never the device's name,
/// which often holds a person's, or its model.
struct OutgoingDevice: Equatable, Sendable {
    enum Kind: String, Sendable {
        case iphone, ipad

        @MainActor static var current: Kind {
            UIDevice.current.userInterfaceIdiom == .pad ? .ipad : .iphone
        }
    }

    let kind: Kind
    /// Whether panels open beside the chat (`PanelPlacement`).
    let wide: Bool

    var wire: [String: Any] { ["kind": kind.rawValue, "app": "ios", "wide": wide] }
}
