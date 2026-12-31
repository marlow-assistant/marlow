import Testing
@testable import Marlow

struct PanelPlacementTests {
    /// An 11-inch iPad in landscape, and most of one beside a slim app.
    @Test func panelsDockInAWideWindow() {
        #expect(PanelPlacement.docks(width: 1180, isTall: true))
        #expect(PanelPlacement.docks(width: 900, isTall: true))
    }

    /// The same iPad in portrait, and half of it in landscape.
    @Test func panelsStaySheetsWhereTheChatWouldBeSqueezed() {
        #expect(!PanelPlacement.docks(width: 820, isTall: true))
        #expect(!PanelPlacement.docks(width: 590, isTall: true))
        #expect(!PanelPlacement.docks(width: 0, isTall: true))
    }

    /// A big iPhone on its side is wide enough but has no height for a list.
    @Test func panelsStaySheetsOnAPhoneInLandscape() {
        #expect(!PanelPlacement.docks(width: 956, isTall: false))
    }

    /// Each on its own button's side; Marlow's is in the middle, and opens on
    /// the right (Mike, 2026-12-30).
    @Test func aPanelOpensOnItsButtonsSide() {
        #expect(PanelPlacement.edge(of: .ideas) == .leading)
        #expect(PanelPlacement.edge(of: .todos) == .leading)
        #expect(PanelPlacement.edge(of: .marlow) == .trailing)
        #expect(PanelPlacement.edge(of: .settings) == .trailing)
    }

    @Test func aDockedPanelsOwnButtonClosesIt() {
        #expect(PanelPlacement.afterTap(.todos, open: .todos, docked: true) == nil)
        #expect(PanelPlacement.afterTap(.ideas, open: .todos, docked: true) == .ideas)
        #expect(PanelPlacement.afterTap(.todos, open: nil, docked: true) == .todos)
    }

    /// Over the chat, the sheet covers the button and Done closes it. A
    /// keyboard shortcut pressed twice leaves it open, as before.
    @Test func aSheetIsNotClosedByItsButton() {
        #expect(PanelPlacement.afterTap(.todos, open: .todos, docked: false) == .todos)
    }
}
