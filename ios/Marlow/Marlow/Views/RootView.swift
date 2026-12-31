import SwiftUI

/// Not yet paired is the app's launch state. Once paired, the chat screen
/// (step 4 of docs/tasks/ios-minimal-client.md) takes over.
struct RootView: View {
    @EnvironmentObject private var session: SessionStore
    @EnvironmentObject private var location: LocationProvider

    // `ChatView` brings its own `NavigationStack`: see its `body`.
    var body: some View {
        #if DEBUG
        if let fixture = UIFixture.state {
            ChatView(store: UIFixture.makeStore(state: fixture))
        } else {
            pairedOrPairing
        }
        #else
        pairedOrPairing
        #endif
    }

    @ViewBuilder private var pairedOrPairing: some View {
        if let deviceToken = session.deviceToken {
            ChatView(deviceToken: deviceToken, location: location)
        } else {
            NavigationStack { PairingView() }
        }
    }
}

#Preview {
    RootView().environmentObject(SessionStore()).environmentObject(LocationProvider())
}
