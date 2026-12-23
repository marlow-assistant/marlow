import Testing
@testable import Marlow

/// Numbered lists carry their source start number
/// (docs/tasks/ios-chat-ux-gaps.md §5) — before, the renderer counted from 1
/// for every block, so a list resumed after a paragraph restarted at "1.".
struct MarkdownBlockParserTests {

    @Test func aListStartingAtOneStartsAtOne() {
        #expect(MarkdownBlockParser.parse("1. first\n2. second")
                == [.numbered(start: 1, items: ["first", "second"])])
    }

    @Test func aListResumedAfterAParagraphKeepsItsNumber() {
        let source = "1. one\n2. two\n3. three\n\nAn aside.\n\n4. four\n5. five"
        #expect(MarkdownBlockParser.parse(source) == [
            .numbered(start: 1, items: ["one", "two", "three"]),
            .paragraph("An aside."),
            .numbered(start: 4, items: ["four", "five"]),
        ])
    }

    /// CommonMark takes only the first number; later items count up from it,
    /// so the lazy "1. 1. 1." style still renders 1, 2, 3.
    @Test func laterItemNumbersAreIgnored() {
        #expect(MarkdownBlockParser.parse("1. a\n1. b\n1. c")
                == [.numbered(start: 1, items: ["a", "b", "c"])])
    }

    /// The renderer computes `start + index`; an uncapped start near
    /// `Int.max` would trap there on the second item.
    @Test func aStartPastNineDigitsFallsBackToOne() {
        #expect(MarkdownBlockParser.parse("9223372036854775807. a\n2. b")
                == [.numbered(start: 1, items: ["a", "b"])])
        #expect(MarkdownBlockParser.parse("99999999999999999999. big")
                == [.numbered(start: 1, items: ["big"])])
    }

    @Test func nineDigitsIsStillAStart() {
        #expect(MarkdownBlockParser.parse("123456789. a")
                == [.numbered(start: 123456789, items: ["a"])])
    }
}

/// GFM tables (2026-10-14): before, these fell through to a paragraph and
/// showed as raw pipe text.
struct MarkdownTableParserTests {

    @Test func aTableParsesHeaderAlignmentsAndRows() {
        let source = """
        | Insurer | Annual | Deductible | Notes |
        |:--------|-------:|:----------:|-------|
        | **Current** | $1,240 | $500 | Auto-renews |
        | Northline | $1,130 | $500 | Valid until `Oct 30` |
        """
        #expect(MarkdownBlockParser.parse(source) == [
            .table(
                header: ["Insurer", "Annual", "Deductible", "Notes"],
                alignments: [.left, .right, .center, .none],
                // Inline markdown stays in the cell text, for the inline parse.
                rows: [
                    ["**Current**", "$1,240", "$500", "Auto-renews"],
                    ["Northline", "$1,130", "$500", "Valid until `Oct 30`"],
                ]
            ),
        ])
    }

    @Test func outerPipesAreOptional() {
        #expect(MarkdownBlockParser.parse("a | b\n--|--\n1 | 2") == [
            .table(header: ["a", "b"], alignments: [.none, .none], rows: [["1", "2"]]),
        ])
    }

    /// GFM: missing cells are empty, extra cells are dropped — so the
    /// renderer can index every row by column.
    @Test func raggedRowsArePaddedOrCutToTheHeader() {
        let source = "| a | b | c |\n|---|---|---|\n| 1 |\n| 1 | 2 | 3 | 4 |"
        #expect(MarkdownBlockParser.parse(source) == [
            .table(
                header: ["a", "b", "c"], alignments: [.none, .none, .none],
                rows: [["1", "", ""], ["1", "2", "3"]]
            ),
        ])
    }

    @Test func anEscapedPipeIsCellText() {
        let source = "| cmd | note |\n|---|---|\n| `a \\| b` | x\\|y \\* z |"
        #expect(MarkdownBlockParser.parse(source) == [
            .table(header: ["cmd", "note"], alignments: [.none, .none],
                   rows: [["`a | b`", "x|y \\* z"]]),
        ])
    }

    @Test func emptyCellsSurvive() {
        #expect(MarkdownBlockParser.parse("| a | b |\n|---|---|\n|  | 2 |") == [
            .table(header: ["a", "b"], alignments: [.none, .none], rows: [["", "2"]]),
        ])
    }

    /// The header line ends whatever paragraph was above it, and the first
    /// line without a pipe ends the table.
    @Test func aTableSitsBetweenParagraphsWithoutBlankLines() {
        let source = "Here they are:\n| a | b |\n|---|---|\n| 1 | 2 |\nThat's all."
        #expect(MarkdownBlockParser.parse(source) == [
            .paragraph("Here they are:"),
            .table(header: ["a", "b"], alignments: [.none, .none], rows: [["1", "2"]]),
            .paragraph("That's all."),
        ])
    }

    /// GFM ends a table where another block starts, pipe or not.
    @Test func aListOrHeadingRightAfterATableEndsIt() {
        let source = "| a | b |\n|---|---|\n| 1 | 2 |\n- note: x | y\n## Next | up"
        #expect(MarkdownBlockParser.parse(source) == [
            .table(header: ["a", "b"], alignments: [.none, .none], rows: [["1", "2"]]),
            .bullet(items: ["note: x | y"]),
            .heading(level: 2, text: "Next | up"),
        ])
    }

    @Test func aHeaderWithNoBodyIsStillATable() {
        #expect(MarkdownBlockParser.parse("| a | b |\n|:-:|--:|") == [
            .table(header: ["a", "b"], alignments: [.center, .right], rows: []),
        ])
    }

    /// Not tables: GFM requires the delimiter row's cell count to match the
    /// header's, and dashes in every delimiter cell.
    @Test func nearMissesStayParagraphs() {
        #expect(MarkdownBlockParser.parse("| a | b |\n|---|")
                == [.paragraph("| a | b |\n|---|")])
        #expect(MarkdownBlockParser.parse("| a | b |\n|---|:x:|")
                == [.paragraph("| a | b |\n|---|:x:|")])
        #expect(MarkdownBlockParser.parse("| a | b |\n| : | : |")
                == [.paragraph("| a | b |\n| : | : |")])
    }

    /// A reply mid-stream: the header has arrived but not the delimiter, so
    /// it reads as a paragraph until the next tick brings the rest.
    @Test func aHeaderAloneIsAParagraph() {
        #expect(MarkdownBlockParser.parse("| a | b |") == [.paragraph("| a | b |")])
    }

    @Test func aPipeInProseIsNotATable() {
        #expect(MarkdownBlockParser.parse("this | that\nand more")
                == [.paragraph("this | that\nand more")])
    }
}


/// Blockquotes (2026-12-23): before, `> text` fell through to a paragraph and
/// the inline parse dropped the marker, so a quote read as ordinary prose.
/// The web client (`marked`) already rendered them.
struct MarkdownQuoteParserTests {

    @Test func aQuoteHoldsItsLinesAsAParagraph() {
        #expect(MarkdownBlockParser.parse("> first\n> second")
                == [.quote([.paragraph("first\nsecond")])])
    }

    /// The space after `>` is optional, and so is leading indentation.
    @Test func theSpaceAfterTheMarkerIsOptional() {
        #expect(MarkdownBlockParser.parse(">tight\n  > indented")
                == [.quote([.paragraph("tight\nindented")])])
    }

    /// The quote's body is markdown in its own right: lists, headings and
    /// nested quotes inside it parse as blocks.
    @Test func aQuoteContainsBlocks() {
        let source = "> ## Note\n> - one\n> - two\n>\n> > nested"
        #expect(MarkdownBlockParser.parse(source) == [
            .quote([
                .heading(level: 2, text: "Note"),
                .bullet(items: ["one", "two"]),
                .quote([.paragraph("nested")]),
            ]),
        ])
    }

    /// A quote interrupts a paragraph, and the first line without `>` ends it.
    @Test func aQuoteSitsBetweenParagraphs() {
        let source = "She wrote:\n> on my way\nSo that's settled."
        #expect(MarkdownBlockParser.parse(source) == [
            .paragraph("She wrote:"),
            .quote([.paragraph("on my way")]),
            .paragraph("So that's settled."),
        ])
    }

    @Test func aQuoteEndsATable() {
        let source = "| a | b |\n|---|---|\n| 1 | 2 |\n> x | y"
        #expect(MarkdownBlockParser.parse(source) == [
            .table(header: ["a", "b"], alignments: [.none, .none], rows: [["1", "2"]]),
            .quote([.paragraph("x | y")]),
        ])
    }

    /// A `>` mid-line is just a character.
    @Test func aGreaterThanInProseIsNotAQuote() {
        #expect(MarkdownBlockParser.parse("3 > 2") == [.paragraph("3 > 2")])
    }
}

/// Horizontal rules (2026-12-23): before, `---` showed as literal dashes,
/// and a line of text directly above one showed raw too.
struct MarkdownRuleParserTests {

    @Test func dashesStarsAndUnderscoresAreRules() {
        #expect(MarkdownBlockParser.parse("---\n***\n___\n- - -\n* * *\n-----")
                == Array(repeating: .rule, count: 6))
    }

    @Test func aRuleSeparatesParagraphs() {
        #expect(MarkdownBlockParser.parse("Before.\n\n---\n\nAfter.")
                == [.paragraph("Before."), .rule, .paragraph("After.")])
    }

    /// CommonMark's setext headings: a run of `=` or `-` directly under a
    /// paragraph line makes it a heading rather than drawing a rule.
    @Test func aRuleRightUnderTextMakesItAHeading() {
        #expect(MarkdownBlockParser.parse("Title\n===\nSubtitle\n---\nBody")
                == [.heading(level: 1, text: "Title"), .heading(level: 2, text: "Subtitle"), .paragraph("Body")])
    }

    /// Two dashes, or dashes mixed with text, are not a rule.
    @Test func nearMissesStayText() {
        #expect(MarkdownBlockParser.parse("--") == [.paragraph("--")])
        #expect(MarkdownBlockParser.parse("--- and more") == [.paragraph("--- and more")])
        #expect(MarkdownBlockParser.parse("-*-") == [.paragraph("-*-")])
    }

    /// `* * *` would otherwise read as a bullet whose text is `* *`.
    @Test func aStarRuleAfterAListEndsIt() {
        #expect(MarkdownBlockParser.parse("* a\n* * *")
                == [.bullet(items: ["a"]), .rule])
    }
}

/// Nested lists (2026-12-23): before, every line was trimmed, so a sub-list
/// flattened into its parent and a numbered list inside bullets split it.
struct MarkdownNestedListParserTests {

    @Test func anIndentedBulletNestsUnderItsItem() {
        let source = "- fruit\n  - apple\n  - pear\n- veg"
        #expect(MarkdownBlockParser.parse(source) == [
            .bullet(items: [
                MarkdownListItem(text: "fruit", children: [.bullet(items: ["apple", "pear"])]),
                "veg",
            ]),
        ])
    }

    @Test func aNumberedListNestsInsideBullets() {
        let source = "- steps\n    1. one\n    2. two\n- done"
        #expect(MarkdownBlockParser.parse(source) == [
            .bullet(items: [
                MarkdownListItem(text: "steps", children: [.numbered(start: 1, items: ["one", "two"])]),
                "done",
            ]),
        ])
    }

    @Test func nestingGoesMoreThanOneLevel() {
        let source = "1. a\n   - b\n     - c\n2. d"
        #expect(MarkdownBlockParser.parse(source) == [
            .numbered(start: 1, items: [
                MarkdownListItem(text: "a", children: [
                    .bullet(items: [MarkdownListItem(text: "b", children: [.bullet(items: ["c"])])]),
                ]),
                "d",
            ]),
        ])
    }

    /// An indented line that isn't a marker continues its item's text.
    @Test func anIndentedLineContinuesItsItem() {
        #expect(MarkdownBlockParser.parse("- a long\n  item\n- b")
                == [.bullet(items: ["a long\nitem", "b"])])
    }

    /// A blank line inside an item is fine when the item goes on indented.
    @Test func aBlankLineBeforeASubListKeepsIt() {
        #expect(MarkdownBlockParser.parse("- a\n\n  - b\n- c") == [
            .bullet(items: [MarkdownListItem(text: "a", children: [.bullet(items: ["b"])]), "c"]),
        ])
    }

    /// The whole list can sit indented; its own items are still siblings.
    @Test func anIndentedListStillHasSiblings() {
        #expect(MarkdownBlockParser.parse("  - a\n  - b") == [.bullet(items: ["a", "b"])])
    }

    @Test func anUnindentedLineAfterAListIsAParagraph() {
        #expect(MarkdownBlockParser.parse("- a\n  - b\nAfter")
                == [.bullet(items: [MarkdownListItem(text: "a", children: [.bullet(items: ["b"])])]),
                    .paragraph("After")])
    }
}

/// Found by review, 2026-12-23.
struct MarkdownNestingEdgeTests {

    /// A table under an item is the item's child, not more of its text.
    @Test func aTableUnderAListItemIsATable() {
        let source = "- Compared:\n  | a | b |\n  |---|---|\n  | 1 | 2 |"
        #expect(MarkdownBlockParser.parse(source) == [
            .bullet(items: [MarkdownListItem(text: "Compared:", children: [
                .table(header: ["a", "b"], alignments: [.none, .none], rows: [["1", "2"]]),
            ])]),
        ])
    }

    /// Nesting recurses in the parser and again in the view, on a message
    /// that stays in the transcript: a line of thousands of `>` must not run
    /// either out of stack on every launch. Past the cap it's plain text.
    @Test func deepNestingStopsAtTheCap() {
        let blocks = MarkdownBlockParser.parse(String(repeating: ">", count: 10_000) + " x")
        var depth = 0
        var level = blocks
        while case .quote(let inner)? = level.first {
            depth += 1
            level = inner
        }
        #expect(depth == MarkdownBlockParser.maxDepth)
        if case .paragraph? = level.first {} else { Issue.record("expected the rest as text, got \(level)") }
    }
}

/// GFM task lists (2026-12-23): before, `[x]` and `[ ]` showed literally.
struct MarkdownTaskListParserTests {

    @Test func aTaskItemCarriesItsStateWithoutTheBox() {
        #expect(MarkdownBlockParser.parse("- [x] done\n- [X] also done\n- [ ] todo") == [
            .bullet(items: [
                MarkdownListItem(text: "done", checked: true),
                MarkdownListItem(text: "also done", checked: true),
                MarkdownListItem(text: "todo", checked: false),
            ]),
        ])
    }

    @Test func aPlainItemIsNotATask() {
        #expect(MarkdownBlockParser.parse("- plain\n- [link](https://example.com)\n- [y] no")
                == [.bullet(items: ["plain", "[link](https://example.com)", "[y] no"])])
    }

    @Test func numberedAndNestedTasksWork() {
        #expect(MarkdownBlockParser.parse("1. [ ] first\n   - [x] sub") == [
            .numbered(start: 1, items: [
                MarkdownListItem(text: "first", checked: false, children: [
                    .bullet(items: [MarkdownListItem(text: "sub", checked: true)]),
                ]),
            ]),
        ])
    }
}
