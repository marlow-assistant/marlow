import CoreGraphics

/// How the chat behaves around a keyboard (docs/tasks/ipad.md). Pure, so it
/// can be tested without one.
enum KeyboardRules {
    /// Whether the transcript getting shorter should carry the last message up
    /// with it, rather than leave it under the keyboard (Mike, 2026-12-30).
    /// Only for someone already at the bottom: older messages being read stay
    /// put. Also covers the composer growing a line or a card appearing.
    static func keepsLastMessageInView(oldHeight: CGFloat, newHeight: CGFloat, isFarFromBottom: Bool) -> Bool {
        oldHeight > 0 && newHeight < oldHeight && !isFarFromBottom
    }

    enum Submit: Equatable { case sendDraft, finishDictation, nothing }

    /// Return on a hardware keyboard. The field keeps its focus while
    /// dictating, so Return can arrive then; it does what the send arrow does.
    static func submit(isRecording: Bool, canSend: Bool) -> Submit {
        if isRecording { return .finishDictation }
        return canSend ? .sendDraft : .nothing
    }
}
