import SwiftUI

/// Whether Ideas, To-dos, the Marlow panel and Settings open beside the chat or
/// over it, and on which side (docs/tasks/ipad.md).
enum PanelPlacement {
    static let panelWidth: CGFloat = 380
    /// What the chat needs beside a panel: about an iPhone and a half.
    private static let chatWidth: CGFloat = 520

    /// `isTall` is the vertical size class: a big iPhone on its side is wide
    /// enough but has no height for a list.
    static func docks(width: CGFloat, isTall: Bool) -> Bool {
        isTall && width >= chatWidth + panelWidth
    }

    /// Half the window for something to read, which needs more than a list
    /// does, as long as the chat keeps its share.
    static func readingWidth(window: CGFloat) -> CGFloat {
        max(panelWidth, min(window / 2, window - chatWidth, 800))
    }

    static func edge(of panel: PanelCommand) -> HorizontalEdge {
        switch panel {
        case .ideas, .todos: return .leading
        // Marlow's button is in the middle; Mike chose the right (2026-12-30).
        case .marlow, .settings: return .trailing
        }
    }

    /// What is open after a tap on a panel's button. Beside the chat the button
    /// stays in reach, so it closes its own panel too.
    static func afterTap(_ tapped: PanelCommand, open: PanelCommand?, docked: Bool) -> PanelCommand? {
        docked && open == tapped ? nil : tapped
    }
}

/// A panel's sheet on an iPad: a form sheet's width, and taller. A form sheet used
/// about 60% of an iPad held upright, and these are lists that always scroll
/// (Mike's iPad, 2026-12-31). A shorter window gets what fits. iPhone sheets
/// ignore it.
struct PanelSheetSizing: PresentationSizing {
    static let height: CGFloat = 960

    func proposedSize(for root: PresentationSizingRoot, context: PresentationSizingContext) -> ProposedViewSize {
        let form = FormPresentationSizing.form.proposedSize(for: root, context: context)
        return ProposedViewSize(width: form.width, height: Self.height)
    }
}

/// What a panel needs to know when it is beside the chat rather than a sheet.
struct PanelDock {
    var close: () -> Void
    /// Goes up when a reply ends and when the app comes back. A sheet is fetched on opening and
    /// soon closed; a docked panel stays while Marlow changes what it lists.
    var refresh: Int
    /// By the approval card or voice mode. Anything the panel has presented
    /// must get out of the card's way: dismissing `ChatView`'s own sheet used
    /// to take it along.
    var isCovered: Bool
    /// Dictation or voice mode: no voice sample may play into it.
    var micInUse: Bool
    /// A reply being read aloud. It and a voice sample stop each other.
    var isReading: Bool
    var stopReading: () -> Void
}

extension EnvironmentValues {
    /// Nil in a sheet.
    @Entry var panelDock: PanelDock?
}

/// Done on a sheet, an X beside the chat. Escape does the same.
struct PanelCloseButton: View {
    var onClose: () -> Void = {}
    @Environment(\.dismiss) private var dismiss
    @Environment(\.panelDock) private var dock

    var body: some View {
        Group {
            if let dock {
                Button {
                    onClose()
                    dock.close()
                } label: {
                    Image(systemName: "xmark")
                }
                .accessibilityLabel("Close")
                // Escape is meant for the cover, not for what is under it.
                .disabled(dock.isCovered)
            } else {
                Button("Done") {
                    onClose()
                    dismiss()
                }
            }
        }
        .keyboardShortcut(.cancelAction)
    }
}
