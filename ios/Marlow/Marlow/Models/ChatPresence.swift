import Foundation

/// What Marlow is doing right now: nothing, or what the turn in flight is up
/// to. The status at the foot of the chat says it; the header's ring only
/// shows that there is something.
///
/// The per-message playback (`ChatStore`'s `ActivityPlaybackState`) already
/// paces and coalesces the labels; this only picks WHICH message's label is
/// shown, and where.
enum ChatPresence: Equatable {
    case idle
    case active(String)

    /// The OLDEST in-flight reply wins, not the newest. The server runs one
    /// turn at a time, so with two sends queued the older one is the one
    /// actually working, and the newer sits on its default "Thinking…" label.
    /// Showing the newest would say "Thinking…" while the real turn searches
    /// the web.
    ///
    /// The whole transcript is searched, not its tail: a retry restarts the
    /// failed reply where it is, however far back.
    ///
    /// `.stalled` is left out on purpose. Its row carries its own explanation
    /// (the fast poll window closed and checking continues in the background),
    /// and a status still claiming "Thinking…" half an hour later would be a
    /// claim nobody is checking.
    static func of(_ messages: some BidirectionalCollection<ChatMessage>) -> ChatPresence {
        guard let reply = messages.first(where: isInFlightReply) else {
            return .idle
        }

        if reply.status == .sending { return .active("Sending…") }
        let label = reply.activityLabel ?? TurnActivity.thinking
        // The reply is already typing itself into the transcript, so
        // "Thinking…" would contradict what is on screen.
        if label == TurnActivity.thinking, !(reply.streamedText ?? "").isEmpty {
            return .active(TurnActivity.writing)
        }
        return .active(label)
    }

    /// The status at the foot of the chat: what it says, and the row it is
    /// drawn in: always the last, whichever turn it describes. Inside a row
    /// rather than after them because `scrollTo` and `ReplyFollow` work on
    /// rows, and would leave it below the fold.
    struct Status: Equatable {
        let rowId: UUID
        let label: String
    }

    static func status(in messages: some BidirectionalCollection<ChatMessage>) -> Status? {
        guard case .active(let label) = of(messages),
              let last = messages.last else { return nil }
        return Status(rowId: last.id, label: label)
    }

    private static func isInFlightReply(_ message: ChatMessage) -> Bool {
        guard message.role == .assistant else { return false }
        switch message.status {
        case .sending, .running: return true
        case .stalled, .done, .error: return false
        }
    }
}
