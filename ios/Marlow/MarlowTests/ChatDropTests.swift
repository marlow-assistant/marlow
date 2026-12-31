import Foundation
import Testing
import UniformTypeIdentifiers
@testable import Marlow

/// Things dragged onto the chat from another app (docs/tasks/ipad.md, part 3).
/// Real `NSItemProvider`s; what a real app hands over is only seen on an iPad.
@MainActor
struct ChatDropTests {

    /// A provider that records when its bytes were asked for.
    private final class Asked: @unchecked Sendable {
        private let lock = NSLock()
        private var _count = 0
        var count: Int { lock.withLock { _count } }
        func note() { lock.withLock { _count += 1 } }
    }

    private func provider(_ name: String, asked: Asked) -> NSItemProvider {
        let provider = NSItemProvider()
        provider.suggestedName = name
        provider.registerDataRepresentation(forTypeIdentifier: UTType.pdf.identifier, visibility: .all) { done in
            asked.note()
            done(Data("%PDF-1.7\n".utf8), nil)
            return nil
        }
        return provider
    }

    /// iPadOS only honours a load that starts while the drop is being handled.
    /// The share sheet's one-at-a-time loop would lose all but the first.
    @Test func everyLoadStartsBeforeAnyIsWaitedFor() async {
        let asked = Asked()
        let pending = (0..<3).map { ShareItemLoader.begin(provider("f\($0)", asked: asked)) }
        let deadline = Date().addingTimeInterval(5)
        while asked.count < 3, Date() < deadline { try? await Task.sleep(for: .milliseconds(10)) }
        #expect(asked.count == 3)

        var names: [String] = []
        for load in pending {
            if case .attachment(.file(let file)) = await load() { names.append(file.name) }
        }
        #expect(names == ["f0.pdf", "f1.pdf", "f2.pdf"])
    }

    @Test func aLinkAndSelectedTextAreWords() async {
        let link = ShareItemLoader.begin(NSItemProvider(object: URL(string: "https://example.com/a")! as NSURL))
        let text = ShareItemLoader.begin(NSItemProvider(object: "a selection" as NSString))
        #expect(await link() == .text("https://example.com/a"))
        #expect(await text() == .text("a selection"))
    }

    /// A link that won't load is not dropped in silence: another
    /// representation is used, or the notice says it couldn't be read.
    @Test func wordsThatWontLoadAreNotLostInSilence() async {
        func brokenLink() -> NSItemProvider {
            let provider = NSItemProvider()
            provider.registerDataRepresentation(forTypeIdentifier: UTType.url.identifier, visibility: .all) { done in
                done(nil, URLError(.cannotDecodeContentData))
                return nil
            }
            return provider
        }
        #expect(await ShareItemLoader.begin(brokenLink())() == .attachment(.unreadable))
        let alsoPDF = brokenLink()
        alsoPDF.registerDataRepresentation(forTypeIdentifier: UTType.pdf.identifier, visibility: .all) { done in
            done(Data("%PDF-1.7\n".utf8), nil)
            return nil
        }
        guard case .attachment(.file) = await ShareItemLoader.begin(alsoPDF)() else {
            Issue.record("the PDF was not used")
            return
        }
    }

    /// Nothing past the cap is read, and the notice says so.
    @Test func itemsPastTheRoomLeftAreNotLoaded() async {
        let asked = Asked()
        let drop = ShareItemLoader.beginDrop((0..<5).map { provider("f\($0)", asked: asked) }, room: 2)
        for load in drop.loads { _ = await load() }
        #expect(drop.loads.count == 2)
        #expect(drop.leftSomeOut)
        #expect(asked.count == 2)
    }

    /// Words take no room: a link still lands with six files staged.
    @Test func wordsLandWithNoRoomLeft() async {
        let drop = ShareItemLoader.beginDrop([NSItemProvider(object: "a selection" as NSString)], room: 0)
        #expect(drop.loads.count == 1)
        #expect(!drop.leftSomeOut)
    }

    @Test func droppedWordsGoUnderWhatIsTyped() {
        #expect(ChatDrop.joined("", "https://example.com/a\n") == "https://example.com/a")
        #expect(ChatDrop.joined("What's this?", "https://example.com/a") == "What's this?\nhttps://example.com/a")
        #expect(ChatDrop.joined("typed", "  \n") == "typed")
    }

    @Test func oneNoticeForABatch() {
        var staged = StagedAttachments()
        var tally = StagingTally()
        tally.add(.unreadable, to: &staged)
        #expect(tally.notice == "Couldn't read that file.")
        tally.add(.unreadable, to: &staged)
        #expect(tally.notice == "Couldn't read 2 of those files.")
        tally.add(.tooLarge(name: "big.mov"), to: &staged)
        #expect(tally.notice == StagedAttachments.Refusal.fileTooLarge(name: "big.mov").notice)
        tally.add(.file(StagedFile(name: "a.pdf", mime: "", data: Data([1]))), to: &staged)
        #expect(staged.count == 1)
    }
}
