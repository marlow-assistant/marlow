import UIKit
import WidgetKit

/// Asks iOS to redraw the Today widget once a change has reached the box.
/// Leaving the app asks too (`MarlowApp`), but at once: a to-do ticked on the
/// way out may still be on its way then, and the widget would fetch the old
/// list. Only when not in front, where iOS throttles it.
enum TodayRefresh {
    @MainActor static func changed() {
        guard UIApplication.shared.applicationState != .active else { return }
        WidgetCenter.shared.reloadAllTimelines()
    }
}
