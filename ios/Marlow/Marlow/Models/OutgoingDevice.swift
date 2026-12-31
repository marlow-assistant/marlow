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
    /// Whether panels open beside the chat (`PanelPlacement`). Nil, and absent
    /// on the wire, until the window has been measured: a message resent at
    /// launch goes out before layout, and "narrow" would be a guess.
    let wide: Bool?

    var wire: [String: Any] {
        var fields: [String: Any] = ["kind": kind.rawValue, "app": "ios"]
        if let wide { fields["wide"] = wide }
        return fields
    }
}
