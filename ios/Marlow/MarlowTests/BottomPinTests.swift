import CoreGraphics
import Foundation
import Testing
@testable import Marlow

struct BottomPinTests {
    private let now = Date(timeIntervalSince1970: 1_000)

    /// 3000pt of messages in an 800x1000 view, `short` points above the end.
    /// As SwiftUI reports it (iPad simulator, 2026-12-30): the container leaves
    /// the 132pt header out, and the offset starts above it.
    private func layout(_ short: CGFloat = 0, content: CGFloat = 3000, width: CGFloat = 800, height: CGFloat = 1000,
                        offset: CGFloat? = nil) -> BottomPin.Layout {
        .init(contentHeight: content, offset: (offset ?? content - height - short) - 132,
              container: CGSize(width: width, height: height), topInset: 132)
    }

    @Test func theKeyboardPushesTheLastMessageUp() {
        #expect(BottomPin().changed(from: layout(), to: layout(height: 600, offset: 2000), now: now) == .glide)
    }

    /// `scrollTo` lands on the last row, a little short of the content's end.
    @Test func restingOnTheLastRowCountsAsTheBottom() {
        #expect(BottomPin().changed(from: layout(30), to: layout(height: 600, offset: 1970), now: now) == .glide)
    }

    /// `ReplyFollow` leaves a long reply pinned at its start, its end below the
    /// fold. A notice or a growing composer must not throw that away.
    @Test func readingPartwayUpALongReplyStaysPut() {
        #expect(BottomPin().changed(from: layout(200), to: layout(height: 950, offset: 1800), now: now) == .none)
        #expect(BottomPin().changed(from: layout(200), to: layout(width: 400, offset: 1800), now: now) == .none)
    }

    @Test func theKeyboardLeavingOrAPlainScrollDoesNothing() {
        #expect(BottomPin().changed(from: layout(height: 600), to: layout(offset: 2000), now: now) == .none)
        #expect(BottomPin().changed(from: layout(), to: layout(500), now: now) == .none)
    }

    /// Rotating or narrowing the window re-wraps every row, and the taller
    /// text can arrive in a later pass than the new width.
    @Test func aNewWidthHoldsTheEndUntilTheTextHasRewrapped() {
        let pin = BottomPin()
        let narrow = layout(width: 400, offset: 2000)
        let wrapped = layout(content: 5000, width: 400, offset: 2000)
        #expect(pin.changed(from: layout(), to: narrow, now: now) == .jump)
        #expect(pin.changed(from: narrow, to: wrapped, now: now.addingTimeInterval(0.1)) == .jump)
        #expect(pin.changed(from: wrapped, to: layout(content: 5100, width: 400, offset: 2000), now: now.addingTimeInterval(5)) == .none)
    }

    @Test func aShortChatOrTheFirstMeasurementIsLeftAlone() {
        #expect(BottomPin().changed(from: layout(content: 300, offset: 0), to: layout(content: 300, height: 600, offset: 0), now: now) == .none)
        #expect(BottomPin().changed(from: .init(contentHeight: 0, offset: 0, container: .zero), to: layout(), now: now) == .none)
    }

    /// Launching into a small window: placed at the end while the window was
    /// still settling, then left past it as the room grew. Measured.
    @Test func launchingIntoASettlingWindowDoesNotRestPastTheEnd() {
        func at(_ offset: CGFloat, _ height: CGFloat, top: CGFloat, content: CGFloat = 993) -> BottomPin.Layout {
            .init(contentHeight: content, offset: offset, container: CGSize(width: 495, height: height), topInset: top)
        }
        let unmeasured = BottomPin.Layout(contentHeight: 2313, offset: 2313, container: CGSize(width: 172, height: 0))
        let pin = BottomPin()
        #expect(pin.changed(from: unmeasured, to: at(580, 413, top: 0), now: now) == .none)
        #expect(pin.changed(from: at(580, 413, top: 0), to: at(448, 519, top: 132), now: now.addingTimeInterval(0.05)) == .jump)

        // A chat that fits, scrolled up under the header for the same reason.
        let short = BottomPin()
        _ = short.changed(from: unmeasured, to: at(36, 413, top: 0, content: 449), now: now)
        #expect(short.changed(from: at(36, 413, top: 0, content: 449), to: at(-96, 519, top: 132, content: 449), now: now.addingTimeInterval(0.05)) == .jump)
    }

    /// The keyboard and its suggestion bar, or a dragged window edge: the
    /// second step arrives while the first is still animating.
    @Test func aShrinkInSeveralStepsKeepsTheEnd() {
        let pin = BottomPin()
        let first = layout(height: 800, offset: 2000), second = layout(height: 600, offset: 2020)
        #expect(pin.changed(from: layout(), to: first, now: now) == .glide)
        #expect(pin.changed(from: first, to: second, now: now.addingTimeInterval(0.05)) == .glide)
    }

    /// A reply streaming in just after a rotation must not pull back someone
    /// who has already flicked up.
    @Test func aFingerEndsTheHold() {
        let pin = BottomPin()
        let narrow = layout(width: 400)
        #expect(pin.changed(from: layout(), to: narrow, now: now) == .jump)
        pin.isTouched = true
        pin.isTouched = false
        #expect(pin.changed(from: narrow, to: layout(300, content: 3040, width: 400), now: now.addingTimeInterval(0.2)) == .none)
    }

    /// The iPad's hide-keyboard key: the room comes back at once and nothing
    /// else moves the messages down into it, which left a gap under the last
    /// one (Mike, 2026-12-30). Measured.
    @Test func theKeyboardLeavingBringsTheLastMessageBackDown() {
        func at(_ height: CGFloat) -> BottomPin.Layout {
            .init(contentHeight: 993, offset: 628, container: CGSize(width: 495, height: height), topInset: 132)
        }
        #expect(BottomPin().changed(from: at(216), to: at(519), now: now) == .glide)

        // Dragged away by a finger, the scroll view settles itself.
        let dragged = BottomPin()
        dragged.isTouched = true
        #expect(dragged.changed(from: at(216), to: at(519), now: now) == .none)
    }

    /// Bouncing past the end is the finger's business.
    @Test func overscrollingByHandIsLeftAlone() {
        #expect(BottomPin().changed(from: layout(), to: layout(-80), now: now) == .none)
    }
}
