import SwiftUI
import UIKit

/// What an empty transcript shows, under the header's avatar. Marlow's voice,
/// kept to two lines: it only has to make the first message obvious. The face
/// leads it at full size, in the large crop: an empty chat is where someone
/// meets Marlow (Mike, 2026-10-16).
struct EmptyChatGreeting: View {
    /// The first transcript fetch hasn't answered yet, so "empty" may only
    /// mean "not loaded": say so rather than greet a returning user as new.
    var loading = false

    var body: some View {
        VStack(spacing: 6) {
            MarlowAvatar(size: 120, crop: .large)
                .padding(.bottom, 10)
                .accessibilityHidden(true)
            Text("Hi, I'm Marlow.")
                .font(.title3.weight(.semibold))
            if loading {
                HStack(spacing: 6) {
                    ProgressView().controlSize(.small)
                    Text("Loading your conversation…")
                }
                .font(.subheadline)
                .foregroundStyle(.secondary)
            } else {
                Text("Ask me anything, or hand me something to keep track of.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
        }
        .multilineTextAlignment(.center)
        .padding(.horizontal, 40)
        .accessibilityElement(children: .combine)
    }
}

/// The chosen portrait, cropped round and pulled in toward the face. At 52pt
/// the whole portrait reads as a dark smudge; the face is what makes it Marlow.
struct MarlowAvatar: View {
    let size: CGFloat
    /// A specific face (the picker's tiles); `nil` follows the stored choice.
    var face: MarlowFace? = nil
    var crop: FaceCrop.Size = .header
    @AppStorage(FacePreference.storageKey) private var storedFaceID = MarlowFace.default.id

    var body: some View {
        FaceCircle(face: face ?? MarlowFace.with(id: storedFaceID), size: size, crop: crop)
            .overlay(Circle().stroke(Color.primary.opacity(0.12), lineWidth: 0.5))
            .shadow(color: .black.opacity(0.25), radius: 6, y: 2)
    }
}

/// The portrait cut to its circle, with no edge or shadow.
struct FaceCircle: View {
    let face: MarlowFace
    let size: CGFloat
    let crop: FaceCrop.Size

    var body: some View {
        let framing = face.crop(crop)
        Image(face.imageName)
            .resizable()
            .aspectRatio(contentMode: .fill)
            // Each face sits right of centre and somewhere above the middle of
            // its portrait; anchor the zoom there so it lands in the circle.
            .scaleEffect(framing.zoom, anchor: framing.anchor)
            .frame(width: size, height: size)
            .clipShape(Circle())
    }
}

/// What Marlow is doing, beside a small rotating arc in the accent colour: the
/// one working status, at the foot of the chat (`ChatPresence.status`).
///
/// Deliberately not a "typing" bubble (Mike, 2026-09-28): most of a turn's
/// wait is tools and thinking, not writing, and three bouncing dots would
/// claim otherwise.
struct WorkingIndicator: View {
    let label: String

    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: 6) {
            arc
            Text(label)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .lineLimit(1)
                .contentTransition(.opacity)
        }
        .animation(.easeInOut(duration: 0.2), value: label)
        .padding(.vertical, 4)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(label)
    }

    private var arc: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30, paused: reduceMotion)) { context in
            let seconds = context.date.timeIntervalSinceReferenceDate
            Circle()
                .trim(from: 0, to: 0.7)
                .stroke(Color.accentColor, style: StrokeStyle(lineWidth: 2.5, lineCap: .round))
                .frame(width: 18, height: 18)
                .rotationEffect(.degrees(reduceMotion ? 0 : (seconds * 360).truncatingRemainder(dividingBy: 360)))
        }
        .frame(width: 22, height: 22)
    }
}
