import Foundation

/// One question asked through Siri (docs/tasks/siri.md): send it, then wait a
/// while for the reply. What isn't ready in time arrives as the usual
/// notification; the message is in the chat either way.
struct SiriAsk {
    enum Outcome: Equatable {
        case replied(String)
        case stillWorking
        case failed
        case unreachable
        case unpaired
    }

    let client: ChatAPI
    let credential: SharedCredential.Reading
    let device: OutgoingDevice?
    /// iOS ends a background action at about 30 seconds. This plus one last
    /// poll (`pollTimeout`) has to fit inside it.
    var wait: Duration = .seconds(24)
    var pollEvery: Duration = .milliseconds(500)
    var trace: (String) -> Void = { _ in }

    static let sendTimeout: TimeInterval = 10
    static let pollTimeout: TimeInterval = 4

    func ask(_ text: String) async -> Outcome {
        guard case .token(let token) = credential else {
            return credential == .missing ? .unpaired : .unreachable
        }
        let deadline = ContinuousClock.now + wait
        var turnId: String
        do {
            // The box picks the thinking effort for a Siri question, by its model.
            turnId = try await client.sendMessage(
                text: text, clientMsgId: UUID().uuidString, imagesBase64: [], files: [], effort: .default,
                location: nil, device: device, ideaId: nil, todoId: nil, quotedText: nil, spoken: .siri,
                timeout: Self.sendTimeout, deviceToken: token
            ).turnId
        } catch APIError.server(status: 401, _) {
            return .unpaired
        } catch {
            return .unreachable
        }
        trace("sent")

        while ContinuousClock.now < deadline {
            if let turn = try? await client.getTurn(turnId, deviceToken: token) {
                switch turn.status {
                case "done":
                    let reply = NotificationShared.plainText(from: turn.resultText ?? "")
                    return reply.isEmpty ? .failed : .replied(reply)
                case "error":
                    return .failed
                case "merged":
                    // Folded into another message's turn, whose reply answers both.
                    if let into = turn.mergedInto { turnId = into }
                default:
                    break
                }
            }
            do { try await Task.sleep(for: pollEvery) } catch {
                trace("cancelled")
                return .stillWorking
            }
        }
        return .stillWorking
    }
}

/// How long each step of a Siri question took, for the device test in
/// docs/tasks/siri.md. Times and outcomes only, never the words. Pulled with
/// `devicectl device copy from`, like the voice trace was.
enum SiriTrace {
    static var file: URL { URL.applicationSupportDirectory.appendingPathComponent("siri-trace.log") }

    static func write(_ line: String, to file: URL = file) {
        let data = Data("\(Date().ISO8601Format(.iso8601(timeZone: .current, includingFractionalSeconds: true))) \(line)\n".utf8)
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        if let handle = try? FileHandle(forWritingTo: file) {
            defer { try? handle.close() }
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: data)
        } else {
            // Written while the phone is locked, so it has to stay writable then.
            try? data.write(to: file, options: .completeFileProtectionUntilFirstUserAuthentication)
        }
    }
}
