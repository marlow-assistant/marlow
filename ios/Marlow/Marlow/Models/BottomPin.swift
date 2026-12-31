import CoreGraphics
import Foundation

/// Keeps someone who is at the end of the transcript at the end when the room
/// around it changes: the keyboard or composer taking height, a rotation, a
/// window resize (Mike, 2026-12-30: the keyboard covered the last message, and
/// rotating there and back left him halfway up). Anyone reading further up is
/// left alone, including partway through a long reply (`ReplyFollow`).
///
/// A class because it is told about every scroll frame, where a `@State` write
/// would redraw the whole transcript.
final class BottomPin {
    struct Layout: Equatable {
        var contentHeight: CGFloat
        var offset: CGFloat
        /// The visible area below the header. The header is `topInset`, and
        /// `offset` starts at its top edge, so the first visible point of the
        /// content is `offset + topInset`.
        var container: CGSize
        var topInset: CGFloat = 0
        var bottomInset: CGFloat = 0

        /// `scrollTo` rests on the last row, whose padding and end marker
        /// leave about 30pt below it. Well short of `isFarFromBottom`, which
        /// is for the jump button and allows a third of a screen.
        fileprivate var isAtBottom: Bool {
            furthest - (offset + topInset) <= 60
        }

        /// Resting past the end, or scrolled at all when everything fits.
        fileprivate var isPastTheEnd: Bool { offset + topInset > max(0, furthest) + 1 }

        fileprivate var fits: Bool { furthest <= 0 }

        /// The first visible point when scrolled right to the end.
        private var furthest: CGFloat { contentHeight + bottomInset - container.height }

        /// The same room and rows, whatever the scroll position.
        fileprivate func isOnlyAScroll(from other: Layout) -> Bool {
            var moved = other
            moved.offset = offset
            return moved == self
        }
    }

    enum Action {
        case none
        /// Animated: rides up with the keyboard.
        case glide
        /// Not animated: every row just moved, so there is nothing to follow.
        case jump
    }

    /// A new width re-wraps every row, and the taller text can arrive a pass
    /// or a rotation animation after the width does. A height can shrink in
    /// steps too, the later ones while the first is still being animated.
    private static let settling: TimeInterval = 0.6
    private var holdUntil = Date.distantPast
    private var launchUntil = Date.distantPast

    /// A finger is on the transcript: it goes where the finger says.
    var isTouched = false {
        didSet {
            guard isTouched else { return }
            holdUntil = .distantPast
            launchUntil = .distantPast
        }
    }

    func changed(from old: Layout, to new: Layout, now: Date = Date()) -> Action {
        guard new.container.height > 0 else { return .none }
        guard old.container.height > 0 else {
            launchUntil = now.addingTimeInterval(Self.settling)
            return .none
        }
        if new.isOnlyAScroll(from: old) { return .none }
        // `InitialBottomScrollAnchor` places the first frame while an iPad
        // window can still be growing, and nothing brings it back after.
        if now < launchUntil, new.isPastTheEnd { return .jump }
        let newWidth = new.container.width != old.container.width
        let holding = now < holdUntil
        if newWidth || new.container.height < old.container.height {
            guard holding || old.isAtBottom else { return .none }
            holdUntil = now.addingTimeInterval(Self.settling)
            guard !new.fits else { return .none }
            return newWidth ? .jump : .glide
        }
        if holding, !new.fits { return .jump }
        // The keyboard left, and took nothing with it: SwiftUI gives the room
        // back but leaves the messages where the keyboard had pushed them.
        return new.isPastTheEnd && !isTouched ? .glide : .none
    }
}
