import AppIntents
import UIKit

/// "Hey Siri, ask Marlow" (docs/tasks/siri.md). Siri asks what to say, because
/// a phrase can't hold free wording: only an app's own fixed choices.
struct AskMarlowIntent: AppIntent {
    static let title: LocalizedStringResource = "Ask Marlow"
    static let description = IntentDescription("Sends Marlow a message and reads the reply aloud.")
    /// Works on a locked phone (Mike, 2027-01-01): needing to unlock would
    /// defeat asking from across the room.
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @Parameter(title: "Message", requestValueDialog: "What should I ask Marlow?")
    var message: String

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let reply = await SiriAsk.run(message, from: "shortcut")
        return .result(dialog: IntentDialog("\(reply)"))
    }
}

/// The same in one breath: "Hey Siri, ask Marlow what's on tomorrow". Siri AI fills
/// in the message from the sentence, going by the descriptions here. Only on iOS
/// 27.3 with Apple Intelligence; elsewhere the system should ignore it and the
/// shortcut above should still work (docs/tasks/siri.md has what is proven).
@available(iOS 27.3, *)
@AppIntent(.tool)
struct AskMarlowTool: AppIntent {
    static let title: LocalizedStringResource = "Ask Marlow"
    static let description = IntentDescription(
        "Passes a question or request to Marlow, the person's own assistant, and returns Marlow's answer. Use it whenever they ask, tell or want something from Marlow. Marlow can see their calendar, email, to-dos, notes and past conversations, and can answer general questions."
    )
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @Parameter(
        title: "Message",
        description: "What to say to Marlow, in the person's own words and complete, without the part that addresses Marlow. For \"ask Marlow what's on tomorrow\", this is \"what's on tomorrow\".",
        requestValueDialog: "What should I ask Marlow?"
    )
    var message: String

    func perform() async throws -> some IntentResult & ReturnsValue<String> & ProvidesDialog {
        let reply = await SiriAsk.run(message, from: "tool")
        return .result(value: reply, dialog: IntentDialog("\(reply)"))
    }
}

extension SiriAsk {
    /// One question through the installed app, and what Siri should say.
    @MainActor
    static func run(_ message: String, from caller: String) async -> String {
        SiriTrace.write("start \(caller) locked=\(!UIApplication.shared.isProtectedDataAvailable)")
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = pollTimeout
        let outcome = await SiriAsk(
            client: APIClient(session: URLSession(configuration: configuration)),
            credential: SharedCredential.read(),
            device: OutgoingDevice(kind: .current, wide: nil),
            trace: { SiriTrace.write($0) }
        ).ask(message)
        SiriTrace.write("end \(outcome.label)")
        return outcome.spoken
    }
}

extension SiriAsk.Outcome {
    var spoken: String {
        switch self {
        case .replied(let reply): reply
        case .stillWorking: "Marlow\u{2019}s still working on it. The answer will come as a notification."
        case .failed: "Marlow couldn\u{2019}t answer that. Have a look in the app."
        case .unreachable: "I couldn\u{2019}t reach Marlow."
        case .unpaired: "Open Marlow and pair it first."
        }
    }

    /// For the trace: no words from the reply.
    var label: String {
        if case .replied(let reply) = self { return "replied chars=\(reply.count)" }
        return "\(self)"
    }
}

struct MarlowShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: AskMarlowIntent(),
            phrases: [
                "Ask \(.applicationName)",
                "Ask \(.applicationName) something",
                "Ask \(.applicationName) a question",
                "Talk to \(.applicationName)",
                "Tell \(.applicationName) something",
            ],
            shortTitle: "Ask Marlow",
            systemImageName: "bubble.left.and.text.bubble.right"
        )
    }
}
