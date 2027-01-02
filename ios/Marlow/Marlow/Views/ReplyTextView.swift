import SwiftUI
import UIKit

/// What can be done with a finished reply, or with words selected in it
/// (docs/tasks/quote-reply.md).
struct ReplyActions {
    var onReply: (String) -> Void
    var onCopyAll: () -> Void = {}
    var isBeingRead = false
    var onReadAloud: () -> Void = {}
    var onStopReading: () -> Void = {}
    /// Nil where there is no room beside the chat.
    var onOpenBeside: (() -> Void)?

    struct WholeAction {
        let title: String
        let symbol: String
        let run: () -> Void
    }

    /// Holding a reply selects its words, so what acts on all of it lives in
    /// that popup too, and says so (Mike, 2027-01-02). Hearing a few selected
    /// words read out isn't worth an item.
    var whole: [WholeAction] {
        var all = [
            isBeingRead
                ? WholeAction(title: "Stop Reading", symbol: "stop.fill", run: onStopReading)
                : WholeAction(title: "Read Entire Message Aloud", symbol: "speaker.wave.2", run: onReadAloud),
            WholeAction(title: "Copy Entire Message", symbol: "doc.on.doc", run: onCopyAll),
        ]
        if let onOpenBeside {
            all.append(WholeAction(title: "Open Beside Chat", symbol: "rectangle.righthalf.inset.filled", run: onOpenBeside))
        }
        return all
    }

    /// The selection popup: Reply first, then the system's own, then the whole
    /// message's.
    func menu(words: String, suggested: [UIMenuElement]) -> UIMenu {
        var items: [UIMenuElement] = []
        if !words.isEmpty {
            items.append(UIAction(title: "Reply", image: UIImage(systemName: "arrowshape.turn.up.left")) { _ in
                onReply(words)
            })
        }
        items += suggested
        items.append(UIMenu(options: .displayInline, children: whole.map { action in
            UIAction(title: action.title, image: UIImage(systemName: action.symbol)) { _ in action.run() }
        }))
        return UIMenu(children: items)
    }
}

/// The whole-message actions alone, for a table, whose cells aren't selectable.
struct WholeReplyMenu: View {
    let actions: ReplyActions

    var body: some View {
        ForEach(actions.whole, id: \.title) { action in
            Button(action: action.run) { Label(action.title, systemImage: action.symbol) }
        }
    }
}

/// A run of a reply as real selectable text: touch and hold for the handles,
/// then the system's popup with Reply in it.
struct ReplyTextView: UIViewRepresentable {
    let text: NSAttributedString
    let actions: ReplyActions
    /// False for code, which scrolls sideways instead.
    var wraps = true

    func makeCoordinator() -> Coordinator { Coordinator(actions: actions) }

    func makeUIView(context: Context) -> SelectableReply {
        let view = SelectableReply()
        view.delegate = context.coordinator
        return view
    }

    func updateUIView(_ view: SelectableReply, context: Context) {
        context.coordinator.actions = actions
        // VoiceOver can't hold for the popup.
        view.accessibilityCustomActions = actions.whole.map { action in
            UIAccessibilityCustomAction(name: action.title) { _ in action.run(); return true }
        }
        // Setting it drops the selection, so only for different text: every
        // poll tick comes through here. `ReplyPieceCache` hands back the object
        // it made before.
        guard context.coordinator.shown !== text else { return }
        context.coordinator.shown = text
        context.coordinator.sizes = [:]
        view.attributedText = text
        // SwiftUI leaves the leading off a text's last line, so this does too.
        // As an inset, not a shorter view: the text container is as tall as the
        // view less its insets, and one too short for the last line drops it.
        view.textContainerInset.bottom = -ReplyText.leading(at: text.length - 1, of: text)
    }

    func sizeThatFits(_ proposal: ProposedViewSize, uiView: SelectableReply, context: Context) -> CGSize? {
        let offered = wraps ? proposal.width ?? .greatestFiniteMagnitude : .greatestFiniteMagnitude
        if let known = context.coordinator.sizes[offered] { return known }
        let fitted = uiView.sizeThatFits(CGSize(width: offered, height: .greatestFiniteMagnitude))
        // The width it used, so a short reply keeps its short bubble.
        let size = CGSize(width: min(ceil(fitted.width), offered), height: fitted.height)
        context.coordinator.sizes[offered] = size
        return size
    }

    @MainActor final class Coordinator: NSObject, UITextViewDelegate {
        var actions: ReplyActions
        var shown: NSAttributedString?
        var sizes: [CGFloat: CGSize] = [:]

        init(actions: ReplyActions) { self.actions = actions }

        func textView(
            _ textView: UITextView, editMenuForTextIn range: NSRange, suggestedActions: [UIMenuElement]
        ) -> UIMenu? {
            actions.menu(words: ReplyText.words(in: textView.attributedText, range: range), suggested: suggestedActions)
        }

        func textViewDidChangeSelection(_ textView: UITextView) {
            (textView as? SelectableReply)?.watchForTapsElsewhere()
        }
    }
}

final class SelectableReply: UITextView, UIGestureRecognizerDelegate {
    private var tapElsewhere: UITapGestureRecognizer?

    init() {
        super.init(frame: .zero, textContainer: nil)
        isEditable = false
        isScrollEnabled = false
        backgroundColor = .clear
        textContainerInset = .zero
        textContainer.lineFragmentPadding = 0
        setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
    }

    @available(*, unavailable) required init?(coder: NSCoder) { fatalError() }

    /// Plain words, not the styled text: no checkbox images, and no font that
    /// follows the paste into a note.
    override func copy(_ sender: Any?) {
        UIPasteboard.general.string = ReplyText.plain(attributedText, range: selectedRange)
    }

    @discardableResult override func resignFirstResponder() -> Bool {
        let resigned = super.resignFirstResponder()
        if resigned { clearSelection() }
        return resigned
    }

    private func clearSelection() {
        if selectedRange.length > 0 { selectedRange = NSRange(location: 0, length: 0) }
    }

    /// A tap inside clears a selection by itself; one anywhere else would leave
    /// it there with nothing to say how to be rid of it.
    func watchForTapsElsewhere() {
        if selectedRange.length == 0 {
            if let tapElsewhere { tapElsewhere.view?.removeGestureRecognizer(tapElsewhere) }
            tapElsewhere = nil
        } else if tapElsewhere == nil, let window {
            let tap = UITapGestureRecognizer(target: self, action: #selector(tappedElsewhere))
            tap.cancelsTouchesInView = false
            tap.delegate = self
            window.addGestureRecognizer(tap)
            tapElsewhere = tap
        }
    }

    @objc private func tappedElsewhere() {
        clearSelection()
        resignFirstResponder()
    }

    override func willMove(toWindow newWindow: UIWindow?) {
        super.willMove(toWindow: newWindow)
        guard newWindow == nil, let tapElsewhere else { return }
        tapElsewhere.view?.removeGestureRecognizer(tapElsewhere)
        self.tapElsewhere = nil
    }

    func gestureRecognizer(_ recognizer: UIGestureRecognizer, shouldReceive touch: UITouch) -> Bool {
        guard recognizer === tapElsewhere else { return true }
        return touch.view?.isDescendant(of: self) != true
    }

    func gestureRecognizer(
        _ recognizer: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith other: UIGestureRecognizer
    ) -> Bool { recognizer === tapElsewhere }
}
