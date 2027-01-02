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

    /// The selection popup: Quote first, then the system's own, then the whole
    /// message's.
    func menu(words: String, suggested: [UIMenuElement]) -> UIMenu {
        var items: [UIMenuElement] = []
        if !words.isEmpty {
            items.append(UIAction(title: "Quote", image: UIImage(systemName: "text.quote")) { _ in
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
/// then the system's popup with Quote in it.
struct ReplyTextView: UIViewRepresentable {
    let text: NSAttributedString
    let actions: ReplyActions
    /// False for code, which scrolls sideways instead.
    var wraps = true

    func makeCoordinator() -> Coordinator { Coordinator(actions: actions) }

    func makeUIView(context: Context) -> Box {
        let box = Box()
        box.reply.delegate = context.coordinator
        return box
    }

    func updateUIView(_ box: Box, context: Context) {
        let view = box.reply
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
        box.overhang = ReplyText.leading(at: text.length - 1, of: text)
    }

    func sizeThatFits(_ proposal: ProposedViewSize, uiView box: Box, context: Context) -> CGSize? {
        let offered = wraps ? proposal.width ?? .greatestFiniteMagnitude : .greatestFiniteMagnitude
        if let known = context.coordinator.sizes[offered] { return known }
        let fitted = box.reply.sizeThatFits(CGSize(width: offered, height: .greatestFiniteMagnitude))
        let height = fitted.height - ReplyText.leading(at: text.length - 1, of: text)
        // The width it used, so a short reply keeps its short bubble.
        let size = CGSize(width: min(ceil(fitted.width), offered), height: height)
        context.coordinator.sizes[offered] = size
        return size
    }

    /// SwiftUI leaves the leading off a text's last line, so this is that much
    /// shorter than the text view in it. A text view itself can't be: one too
    /// short for its last line doesn't draw it, and it ignores a negative inset.
    final class Box: UIView {
        let reply = SelectableReply()
        var overhang: CGFloat = 0 { didSet { setNeedsLayout() } }

        init() {
            super.init(frame: .zero)
            addSubview(reply)
        }

        @available(*, unavailable) required init?(coder: NSCoder) { fatalError() }

        override func layoutSubviews() {
            super.layoutSubviews()
            // The extra point is for rounding: a hair short is short.
            reply.frame = CGRect(x: 0, y: 0, width: bounds.width, height: bounds.height + overhang + 1)
        }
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
        // On an iPad, holding selected words would drag them, and letting go
        // over the chat would drop them in the message being written.
        textDragInteraction?.isEnabled = false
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
        return isElsewhere(touch.view)
    }

    /// In what this is part of (the chat, or a sheet), but not in this. The
    /// expanded popup is in the same window beside those: clearing the
    /// selection under it closes it before the item tapped can run.
    func isElsewhere(_ touched: UIView?) -> Bool {
        guard let touched, !touched.isDescendant(of: self) else { return false }
        var screen: UIView = self
        while let parent = screen.superview, !(parent is UIWindow) { screen = parent }
        return touched.isDescendant(of: screen)
    }

    func gestureRecognizer(
        _ recognizer: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith other: UIGestureRecognizer
    ) -> Bool { recognizer === tapElsewhere }
}
