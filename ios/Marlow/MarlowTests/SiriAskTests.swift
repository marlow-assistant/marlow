import Foundation
import Testing
@testable import Marlow

/// "Hey Siri, ask Marlow" (docs/tasks/siri.md): what is sent, and what Siri
/// says back.
struct SiriAskTests {
    private func ask(
        _ api: FakeChatAPI, credential: SharedCredential.Reading = .token("t"), wait: Duration = .seconds(5)
    ) async -> SiriAsk.Outcome {
        await SiriAsk(
            client: api, credential: credential, device: OutgoingDevice(kind: .iphone, wide: nil),
            wait: wait, pollEvery: .milliseconds(1)
        ).ask("is it raining")
    }

    private func sending() async -> FakeChatAPI {
        let api = FakeChatAPI()
        await api.stubSend(.success(MessageResponse(turnId: "t1")))
        return api
    }

    @Test func theReplyIsSpokenWithoutMarkdown() async {
        let api = await sending()
        await api.stubTurns(
            [.success(.fixture(turnId: "t1", status: "running"))],
            fallback: .success(.fixture(turnId: "t1", status: "done", resultText: "**Yes**, until noon."))
        )
        #expect(await ask(api) == .replied("Yes, until noon."))
    }

    @Test func aSlowReplyIsLeftForTheNotification() async {
        let api = await sending()
        await api.stubTurns([], fallback: .success(.fixture(turnId: "t1", status: "running")))
        #expect(await ask(api, wait: .milliseconds(30)) == .stillWorking)
    }

    /// One dropped poll isn't the end: the message is already with Marlow.
    @Test func aDroppedPollIsTriedAgain() async {
        let api = await sending()
        await api.stubTurns(
            [.failure(URLError(.networkConnectionLost))],
            fallback: .success(.fixture(turnId: "t1", status: "done", resultText: "No."))
        )
        #expect(await ask(api) == .replied("No."))
    }

    /// Folded into another message's turn, whose reply answers both.
    @Test func aMergedTurnIsFollowed() async {
        let api = await sending()
        await api.stubTurns(
            [.success(.fixture(turnId: "t1", status: "merged", mergedInto: "t2"))],
            fallback: .success(.fixture(turnId: "t2", status: "done", resultText: "Both."))
        )
        #expect(await ask(api) == .replied("Both."))
        #expect(await api.getTurnCalls.map(\.turnId) == ["t1", "t2"])
    }

    @Test func aFailedTurnSaysSo() async {
        let api = await sending()
        await api.stubTurns([], fallback: .success(.fixture(turnId: "t1", status: "error")))
        #expect(await ask(api) == .failed)
    }

    @Test func outOfReach() async {
        let api = FakeChatAPI()
        await api.stubSend(.failure(URLError(.cannotConnectToHost)))
        #expect(await ask(api) == .unreachable)
    }

    @Test func notPaired() async {
        #expect(await ask(FakeChatAPI(), credential: .missing) == .unpaired)
        let revoked = FakeChatAPI()
        await revoked.stubSend(.failure(APIError.server(status: 401, detail: nil)))
        #expect(await ask(revoked) == .unpaired)
    }

    /// Siri reads one finished reply, so Marlow is told to be quick and skip the opener.
    @Test func itIsSentAsSpoken() async {
        let api = await sending()
        await api.stubTurns([], fallback: .success(.fixture(turnId: "t1", status: "done", resultText: "No.")))
        _ = await ask(api)
        let sent = await api.sentMessages
        #expect(sent.map(\.text) == ["is it raining"])
        #expect(sent.first?.spoken == .siri)
        #expect(sent.first?.effort == .low)
        #expect(sent.first?.device?.kind == .iphone)
    }
}

/// The trace is pulled off a phone: it must never hold what was said.
struct SiriTraceTests {
    @Test func itKeepsTheLengthNotTheReply() {
        #expect(SiriAsk.Outcome.replied("secret").label == "replied chars=6")
    }

    @Test func linesAreAppended() throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID()).log")
        defer { try? FileManager.default.removeItem(at: file) }
        SiriTrace.write("one", to: file)
        SiriTrace.write("two", to: file)
        let lines = try String(contentsOf: file, encoding: .utf8).split(separator: "\n")
        #expect(lines.map { $0.split(separator: " ").last } == ["one", "two"])
    }
}
