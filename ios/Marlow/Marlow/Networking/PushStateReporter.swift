import Foundation
import UserNotifications

/// What this phone knows about its own notifications and the box can't see:
/// whether iOS lets Marlow notify, and whether registering with Apple and the
/// box worked. Sent to `POST /v1/device/push-state` on every launch, read by
/// `deploy/devices.sh` (docs/tasks/push-status.md), so someone looking after a
/// box can tell why a phone they can't pick up isn't getting notifications.
struct PushStateReport: Equatable, Sendable {
    let permission: String
    let subscribed: Bool
    let error: String?

    /// The server's vocabulary for iOS's authorization status.
    /// Anything else is a 400, so a status a later iOS adds says "unsupported"
    /// rather than losing the whole report.
    static func permission(for status: UNAuthorizationStatus) -> String {
        switch status {
        case .authorized, .ephemeral: return "granted"
        case .denied: return "denied"
        case .notDetermined: return "not_determined"
        case .provisional: return "provisional"
        @unknown default: return "unsupported"
        }
    }
}

/// Holds the latest report until there is a box to send it to. Permission is
/// asked at launch, which can come before the first pairing, and a refusal
/// then would otherwise never reach the box.
@MainActor
final class PushStateReporter {
    private var latest: PushStateReport?
    private let deviceToken: () -> String?
    private let send: (PushStateReport, String) async -> Void

    init(deviceToken: @escaping () -> String?, send: @escaping (PushStateReport, String) async -> Void) {
        self.deviceToken = deviceToken
        self.send = send
    }

    func update(_ report: PushStateReport) async {
        latest = report
        await flush()
    }

    /// Sends the latest report if paired. Resending is harmless: the box
    /// keeps only the newest.
    func flush() async {
        guard let latest, let token = deviceToken() else { return }
        await send(latest, token)
    }
}
