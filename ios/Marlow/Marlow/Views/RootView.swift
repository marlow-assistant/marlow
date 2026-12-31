import SwiftUI

/// Not yet paired is the app's launch state. Once paired, the chat screen
/// (step 4 of docs/tasks/ios-minimal-client.md) takes over.
struct RootView: View {
    @EnvironmentObject private var session: SessionStore
    @EnvironmentObject private var location: LocationProvider
    @State private var statusBarHeight: CGFloat = 0

    var body: some View {
        NavigationStack {
            #if DEBUG
            if let fixture = UIFixture.state {
                ChatView(store: UIFixture.makeStore(state: fixture))
            } else if let deviceToken = session.deviceToken {
                ChatView(deviceToken: deviceToken, location: location)
            } else {
                PairingView()
            }
            #else
            if let deviceToken = session.deviceToken {
                ChatView(deviceToken: deviceToken, location: location)
            } else {
                PairingView()
            }
            #endif
        }
        .environment(\.statusBarHeight, statusBarHeight)
        .onGeometryChange(for: CGFloat.self) { $0.safeAreaInsets.top } action: { statusBarHeight = $0 }
    }
}

#Preview {
    RootView().environmentObject(SessionStore()).environmentObject(LocationProvider())
}
