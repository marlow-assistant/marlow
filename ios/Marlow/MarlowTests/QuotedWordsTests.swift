import Foundation
import SwiftUI
import Testing
import UIKit
@testable import Marlow

/// Replying to words selected in one of Marlow's replies
/// (docs/tasks/quote-reply.md).
@MainActor
struct QuotedWordsSendTests {
    private let quote = IdeaQuote(words: "Take the early ferry.")

    @Test func theWordsGoOutWithTheMessageAndAnOrdinarySendHasNone() async throws {
        let fake = FakeChatAPI()
        await fake.stubSend(.success(MessageResponse(turnId: "t1")))
        await fake.stubTurns([.success(.fixture(turnId: "t1", status: "done", resultText: "Sure."))])
        let store = ChatStore(deviceToken: "tok", client: fake, persistURL: makeTempTranscriptURL(), policy: .test())
        defer { store.cancelActiveWork() }

        store.send(text: "Why?", quote: quote)
        await awaitSettled(store)
        store.send(text: "thanks")
        await awaitSettled(store)

        let sent = try requireCount(await fake.sentMessages, 2)
        #expect(sent[0].text == "Why?")
        #expect(sent[0].quotedText == "Take the early ferry.")
        #expect(sent[0].ideaId == nil && sent[0].todoId == nil)
        #expect(sent[1].quotedText == nil)
        #expect(store.messages.first?.quote == quote)
    }

    @Test func aRetryCarriesTheSameWords() async throws {
        let fake = FakeChatAPI()
        await fake.stubSend(.failure(URLError(.notConnectedToInternet)))
        let store = ChatStore(
            deviceToken: "tok", client: fake, persistURL: makeTempTranscriptURL(), policy: .test(sendMaxAttempts: 1)
        )
        defer { store.cancelActiveWork() }
        store.send(text: "Why?", quote: quote)
        await awaitSettled(store)
        let failed = try requireCount(store.messages, 2)

        await fake.stubSend(.success(MessageResponse(turnId: "t2")))
        await fake.stubTurns([.success(.fixture(turnId: "t2", status: "done", resultText: "Sure."))])
        store.retry(failed[1].id)
        await awaitSettled(store)
        let sent = try requireCount(await fake.sentMessages, 2)
        #expect(sent[1].quotedText == "Take the early ferry.")
    }

    @Test func aRowsWordsDecodeAndRoundTripAsTheServerWritesThem() throws {
        let decoded = try JSONDecoder().decode(IdeaQuote.self, from: Data(#"{"text": "Take the early ferry."}"#.utf8))
        #expect(decoded == quote)
        let object = try JSONSerialization.jsonObject(with: JSONEncoder().encode(quote)) as? [String: String]
        #expect(object == ["text": "Take the early ferry."])
        #expect(throws: (any Error).self) {
            try JSONDecoder().decode(IdeaQuote.self, from: Data(#"{"text": ""}"#.utf8))
        }
    }

    @Test func theBubbleShowsTheWordsAloneAndATapItsEmojiAndTitle() {
        #expect(quote.display == "Take the early ferry.")
        #expect(IdeaQuote(todoId: "t3", emoji: "x", title: "Book the dentist").display == "x Book the dentist")
    }
}

/// A reply as the text a selection runs over.
@MainActor
struct ReplyTextTests {
    private let traits = UITraitCollection(preferredContentSizeCategory: .large)

    private func text(_ markdown: String) -> NSAttributedString {
        ReplyText.attributed(MarkdownBlockParser.parse(markdown), traits: traits)
    }

    private func font(_ text: NSAttributedString, at words: String) -> UIFont? {
        let at = (text.string as NSString).range(of: words)
        guard at.location != NSNotFound else { return nil }
        return text.attribute(.font, at: at.location, effectiveRange: nil) as? UIFont
    }

    @Test func proseRunsTogetherAndOnlyWhatScrollsOrDrawsStandsAlone() {
        let blocks = MarkdownBlockParser.parse("""
        # Title
        One.

        - a
          - b

        | x | y |
        |---|---|
        | 1 | 2 |

        Two.

        > quoted

        ```
        code
        ```
        """)
        let segments = ReplyText.segments(blocks)
        #expect(segments.count == 5)
        guard case .prose(let first) = segments.first else { Issue.record("no prose first"); return }
        #expect(first.count == 3, "one selection runs from the heading through the list")
        #expect(segments.dropFirst().map { if case .prose = $0 { true } else { false } } == [false, true, false, false])
    }

    @Test func aListHoldingATableIsDrawnAsBlocks() {
        let list = MarkdownBlock.bullet(items: [
            MarkdownListItem(text: "a", children: [.table(header: ["x"], alignments: [.none], rows: [])]),
        ])
        #expect(ReplyText.segments([list]) == [.block(list)])
    }

    /// Steps with a command under one of them are the replies most worth
    /// quoting from.
    @Test func aListWithCodeInItStillSelectsEveryItem() {
        let markdown = "3. one\n4. two\n   ```\n   run this\n   ```\n   and then\n5. three\n6. four"
        func texts(_ pieces: [ReplyPiece]) -> [String] {
            pieces.flatMap { piece -> [String] in
                switch piece {
                case .text(let text), .code(let text): [text.string]
                case .quote(let inner), .list(let inner), .indented(_, let inner): texts(inner)
                case .block: ["a block"]
                }
            }
        }
        let pieces = ReplyPieceCache().pieces(for: markdown, traits: UITraitCollection(preferredContentSizeCategory: .large))
        #expect(texts(pieces) == ["3.\tone\n4.\ttwo", "run this", "and then", "5.\tthree\n6.\tfour"])
    }

    @Test func itReadsAsItIsDrawn() {
        #expect(text("Take the **early** ferry.\n\nIt is quieter.").string == "Take the early ferry.\nIt is quieter.")
        #expect(text("3. c\n4. d").string == "3.\tc\n4.\td")
        #expect(text("- a\n  - b\n- c").string == "\u{2022}\ta\n\u{2022}\tb\n\u{2022}\tc")
    }

    @Test func inlineStylesSurvive() {
        let styled = text("plain **bold** *slanted* `code` [site](https://example.com)")
        #expect(font(styled, at: "plain")?.pointSize == 17)
        #expect(font(styled, at: "bold")?.fontDescriptor.symbolicTraits.contains(.traitBold) == true)
        #expect(font(styled, at: "slanted")?.fontDescriptor.symbolicTraits.contains(.traitItalic) == true)
        #expect(font(styled, at: "code")?.fontDescriptor.symbolicTraits.contains(.traitMonoSpace) == true)
        let at = (styled.string as NSString).range(of: "site")
        #expect(at.location != NSNotFound)
        if at.location != NSNotFound {
            #expect(styled.attribute(.link, at: at.location, effectiveRange: nil) as? URL == URL(string: "https://example.com"))
        }
    }

    @Test func textGrowsWithTheReadersTextSize() {
        let big = ReplyText.attributed(
            [.paragraph("plain")], traits: UITraitCollection(preferredContentSizeCategory: .accessibilityLarge)
        )
        #expect((font(big, at: "plain")?.pointSize ?? 0) > 25)
    }

    @Test func selectedWordsArePlainText() {
        let whole = text("- [x] Book\n- [ ] Pack\n\nline one\nline two")
        let words = ReplyText.words(in: whole, range: NSRange(location: 0, length: whole.length))
        #expect(words == "Book\nPack\nline one\nline two")
        let list = text("1. a\n2. b")
        #expect(ReplyText.words(in: list, range: NSRange(location: 0, length: list.length)) == "1. a\n2. b")
        #expect(ReplyText.words(in: list, range: NSRange(location: 2, length: 3)) == "a")
    }

    /// A reply streams as SwiftUI text and settles into this. Any difference
    /// in height is a jump under the reader's eyes as it finishes.
    @Test(arguments: [
        "Short.",
        "A paragraph long enough to wrap on a phone, and then to wrap again, with **bold words** and `code` in it.",
        "One.\n\nTwo.\n\nThree, which is long enough that it wraps onto a second line.",
        "# Title\n\nSome words.\n\n### Smaller\n\nMore words.",
        "- one\n- two, which is long enough that it wraps onto a second line under its own words\n  - nested\n- three",
        "1. one\n2. two\n10. ten",
        "- [x] done\n- [ ] not done",
        "1. one\n2. two\n   ```\n   run this\n   ```\n   and then this\n3. three",
        "- a\n- b\n  > quoted in b\n- c\n  - under c",
    ])
    func settlingDoesNotMoveIt(_ markdown: String) {
        let width: CGFloat = 320
        func height(_ view: some View) -> CGFloat {
            UIHostingController(rootView: view).sizeThatFits(in: CGSize(width: width, height: 10_000)).height
        }
        let streamed = height(MarkdownMessageView(text: markdown, cached: false))
        let settled = height(MarkdownMessageView(text: markdown, actions: ReplyActions(onReply: { _ in })))
        #expect(streamed > 15)
        #expect(abs(streamed - settled) < 1, "\(streamed) streamed, \(settled) settled")
    }

    /// The view is a hair shorter than its text measures (the leading SwiftUI
    /// leaves off). A text container as short as that once dropped the last
    /// line of every reply, with the height still right.
    @Test func everyLineIsLaidOutAtTheSizeItIsGiven() throws {
        let markdown = """
        A first paragraph that is long enough to wrap onto a second line here.

        The last one, before a quote.

        > Quoted words which are also long enough to wrap onto a second line.
        """
        let host = UIHostingController(
            rootView: MarkdownMessageView(text: markdown, actions: ReplyActions(onReply: { _ in })))
        let window = UIWindow(frame: CGRect(x: 0, y: 0, width: 320, height: 800))
        window.rootViewController = host
        window.isHidden = false
        window.layoutIfNeeded()
        func replies(in view: UIView) -> [SelectableReply] {
            (view as? SelectableReply).map { [$0] } ?? view.subviews.flatMap(replies)
        }
        let views = replies(in: host.view)
        #expect(views.count == 2)
        for view in views {
            let layout = try #require(view.textLayoutManager)
            var laidOut = 0
            layout.enumerateTextLayoutFragments(from: nil, options: [.ensuresLayout]) { fragment in
                laidOut += fragment.textLineFragments.reduce(0) { $0 + $1.characterRange.length }
                return true
            }
            #expect(laidOut == view.attributedText.length, "\(view.attributedText.string)")
        }
    }
}

/// The popup over a selection.
@MainActor
struct ReplyMenuTests {
    private func titles(_ menu: UIMenu) -> [String] {
        menu.children.flatMap { child in (child as? UIMenu).map(titles) ?? [child.title] }
    }

    private func press(_ title: String, in menu: UIMenu) {
        for child in menu.children {
            if let sub = child as? UIMenu { press(title, in: sub) }
            if let action = child as? UIAction, action.title == title { action.performWithSender(nil, target: nil) }
        }
    }

    private let system = [UIAction(title: "Copy") { _ in }, UIAction(title: "Select All") { _ in }]

    @Test func replyLeadsThenTheSystemsThenTheWholeMessage() {
        var got: [String] = []
        let actions = ReplyActions(onReply: { got.append($0) }, onReadAloud: { got.append("read") })
        let menu = actions.menu(words: "It is quieter.", suggested: system)
        #expect(titles(menu) == ["Quote", "Copy", "Select All", "Read Entire Message Aloud", "Copy Entire Message"])
        press("Quote", in: menu)
        press("Read Entire Message Aloud", in: menu)
        #expect(got == ["It is quieter.", "read"])
    }

    @Test func whileItIsReadTheMenuStopsItAndAWideWindowCanOpenItBeside() {
        let actions = ReplyActions(onReply: { _ in }, isBeingRead: true, onOpenBeside: {})
        #expect(titles(actions.menu(words: "x", suggested: [])) == [
            "Quote", "Stop Reading", "Copy Entire Message", "Open Beside Chat",
        ])
    }

    /// The expanded popup is a view of its own in the same window. Counting a
    /// tap on it as elsewhere dropped the selection, which closed the popup
    /// before its item ran (Mike's phone, 2027-01-02).
    @Test func aTapOnThePopupIsNotATapElsewhere() {
        let window = UIWindow(frame: CGRect(x: 0, y: 0, width: 320, height: 800))
        let (chat, composer, popup, item) = (UIView(), UIView(), UIView(), UIView())
        let reply = SelectableReply()
        window.addSubview(chat)
        chat.addSubview(reply)
        chat.addSubview(composer)
        window.addSubview(popup)
        popup.addSubview(item)
        #expect(reply.isElsewhere(composer))
        #expect(!reply.isElsewhere(reply))
        #expect(!reply.isElsewhere(item))
    }

    @Test func nothingSelectedIsNothingToReplyTo() {
        let actions = ReplyActions(onReply: { _ in })
        #expect(!titles(actions.menu(words: "", suggested: system)).contains("Quote"))
    }
}
