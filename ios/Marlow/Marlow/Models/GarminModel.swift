import Foundation

/// The two calls the Garmin pane makes, as a seam for tests (same shape as
/// `UsageAPI`). Both answer nil from a box that predates the endpoint.
protocol GarminAPI {
    func garminStatus(deviceToken: String) async throws -> GarminStatus?
    func turnOffGarmin(deviceToken: String) async throws -> GarminStatus?
}

extension APIClient: GarminAPI {}

/// What the Garmin row and pane show, from `GET /v1/garmin`. Fetched each time
/// Settings opens and never persisted: the box's reading is the record. Takes
/// the API and token per call, like `YourDayModel`, because Settings builds it
/// before the session's token is in reach.
@MainActor
final class GarminModel: ObservableObject {
    @Published private(set) var status: GarminStatus?
    /// The box said 404: it predates Garmin, so there is no row at all.
    @Published private(set) var unavailable = false
    @Published private(set) var hasAnswered = false
    @Published private(set) var loadFailed = false
    @Published private(set) var turnOffFailed = false
    @Published private(set) var isTurningOff = false

    /// Hidden until the box has answered, and for good if it doesn't know
    /// Garmin. A failed load still shows it, so the pane can say so.
    var showsRow: Bool { hasAnswered && !unavailable }

    func refresh(api: GarminAPI, deviceToken: String) async {
        do {
            if let fresh = try await api.garminStatus(deviceToken: deviceToken) {
                status = fresh
                unavailable = false
            } else {
                unavailable = true
            }
            loadFailed = false
        } catch {
            // Keeps what was already shown; only the pane's quiet line changes.
            loadFailed = true
        }
        hasAnswered = true
    }

    func turnOff(api: GarminAPI, deviceToken: String) async {
        guard !isTurningOff else { return }
        isTurningOff = true
        defer { isTurningOff = false }
        do {
            if let fresh = try await api.turnOffGarmin(deviceToken: deviceToken) {
                status = fresh
                turnOffFailed = false
                loadFailed = false
            } else {
                unavailable = true
            }
        } catch {
            turnOffFailed = true
        }
    }
}
