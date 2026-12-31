import CoreGraphics

/// How the chat behaves around a keyboard (docs/tasks/ipad.md). Pure, so it
/// can be tested without one.
enum KeyboardRules {
    enum Submit: Equatable { case sendDraft, finishDictation, nothing }

    /// Return on a hardware keyboard. The field keeps its focus while
    /// dictating, so Return can arrive then; it does what the send arrow does.
    /// Nothing under an approval card, which covers the arrow but not the focus.
    static func submit(isRecording: Bool, canSend: Bool, approvalPending: Bool) -> Submit {
        if approvalPending { return .nothing }
        if isRecording { return .finishDictation }
        return canSend ? .sendDraft : .nothing
    }
}
