import SwiftUI

/// The header's four panels, as keyboard shortcuts (docs/tasks/ipad.md).
enum PanelCommand: CaseIterable {
    case ideas, todos, marlow, settings

    var title: String {
        switch self {
        case .ideas: return "Ideas"
        case .todos: return "To-dos"
        case .marlow: return "Marlow"
        case .settings: return "Settings"
        }
    }

    var key: KeyEquivalent {
        switch self {
        case .ideas: return "1"
        case .todos: return "2"
        case .marlow: return "3"
        case .settings: return ","
        }
    }
}

/// What the chat hands the menu: how to open a panel, and whether it may.
struct PanelOpener: Equatable {
    let isEnabled: Bool
    let open: (PanelCommand) -> Void

    /// Off under whatever covers the header's buttons, so a key can't do what
    /// a tap could not. Above all while an approval is pending: nothing may
    /// open over it, or be left open underneath to surprise the user after.
    static func isEnabled(approvalPending: Bool, voiceMode: Bool, whatsNew: Bool, otherCover: Bool) -> Bool {
        !approvalPending && !voiceMode && !whatsNew && !otherCover
    }

    /// `open` is left out: it only writes `ChatView`'s `@State`, so an older
    /// copy works as well as a new one, and comparing on `isEnabled` alone
    /// keeps the menu from rebuilding on every streamed word.
    static func == (a: Self, b: Self) -> Bool { a.isEnabled == b.isEnabled }
}

private struct PanelOpenerKey: FocusedValueKey {
    typealias Value = PanelOpener
}

extension FocusedValues {
    var panelOpener: PanelOpener? {
        get { self[PanelOpenerKey.self] }
        set { self[PanelOpenerKey.self] = newValue }
    }
}

/// Menu commands rather than hidden buttons, so iPadOS lists them in its menu
/// bar and when Command is held. With no chat on screen (pairing) there is no
/// opener and they are off.
struct PanelCommands: Commands {
    @FocusedValue(\.panelOpener) private var opener

    var body: some Commands {
        CommandGroup(replacing: .appSettings) { item(.settings) }
        CommandMenu("Panels") {
            ForEach([PanelCommand.ideas, .todos, .marlow], id: \.self) { item($0) }
        }
    }

    private func item(_ panel: PanelCommand) -> some View {
        Button(panel.title) { opener?.open(panel) }
            .keyboardShortcut(panel.key, modifiers: .command)
            .disabled(opener?.isEnabled != true)
    }
}

extension TodayLink {
    static func panel(for url: URL) -> PanelCommand? {
        switch url {
        case todos: return .todos
        case ideas: return .ideas
        default: return nil
        }
    }
}
