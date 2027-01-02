import SwiftUI

/// Renders a message's markdown with real block structure, not just the inline
/// styling `AttributedString(markdown:)` gives for free.
///
/// Block-level decision (docs/tasks/ios-chat-ux-gaps.md §4): a lightweight,
/// hand-rolled line scanner recognizing fenced code, headings (`#`…`######`),
/// bullet/numbered lists (nested by indentation), GFM tables, blockquotes
/// and horizontal rules — everything else is a paragraph.
/// That covers what Marlow actually writes by default (headings, bullets,
/// bold, fenced code) without pulling in a markdown parser dependency for
/// block types it doesn't use. That "doesn't use" list keeps shrinking:
/// tables went first (Marlow writes them for comparisons, and they showed as
/// raw pipe text — Mike, 2026-10-14), then blockquotes, nested lists and
/// rules (2026-12-23), which showed as plain prose, flattened, and dashes.
/// Inline runs
/// within each block still go through `AttributedString(markdown:)`, so bold,
/// italic, inline code spans and links all work inside headings and list
/// items too, not just plain paragraphs.
///
/// Fenced code is deliberately its own case, not folded into inline code
/// spans: it renders monospaced with `.textSelection(.enabled)` and its own
/// horizontal scroll, so a long line doesn't wrap and lose formatting — and,
/// load-bearing per the doc, stays selectable/copyable exactly like every
/// other message (task 3's whole-message copy still covers the raw text too).
enum MarkdownBlock: Equatable {
    case heading(level: Int, text: String)
    case bullet(items: [MarkdownListItem])
    /// `start` is the first item's source number; later items count up from
    /// it, as in CommonMark. Carried rather than re-derived so a list that
    /// resumes at "4." after an intervening paragraph doesn't restart at "1."
    /// (the paragraph closes the first block and opens a fresh one) —
    /// docs/tasks/ios-chat-ux-gaps.md §5.
    case numbered(start: Int, items: [MarkdownListItem])
    case code(text: String, language: String?)
    /// Every row, header included, has exactly `alignments.count` cells:
    /// short rows are padded with empty cells and long ones cut, as GFM does,
    /// so the renderer never has to index past a row's end.
    case table(header: [String], alignments: [TableAlignment], rows: [[String]])
    /// A `>` blockquote. Its body is parsed as markdown in its own right, so
    /// lists, headings and nested quotes inside it are blocks too. Added
    /// 2026-12-23: before, a quote fell through to a paragraph and the inline
    /// parse dropped the `>`, so it read as ordinary prose.
    case quote([MarkdownBlock])
    /// `---`, `***` or `___` on a line of its own (2026-12-23).
    case rule
    case paragraph(String)
}

/// One list item: its own text, then whatever was indented under it — a
/// sub-list, most often (nested lists, 2026-12-23; before, every line was
/// trimmed and a sub-list flattened into its parent). A string literal is an
/// item with no children, which keeps the flat-list tests readable.
struct MarkdownListItem: Equatable, ExpressibleByStringLiteral {
    var text: String
    /// A GFM task item's box, `[x]` or `[ ]`, taken off `text`; nil for an
    /// ordinary item (task lists, 2026-12-23).
    var checked: Bool?
    var children: [MarkdownBlock] = []

    init(text: String, checked: Bool? = nil, children: [MarkdownBlock] = []) {
        self.text = text
        self.checked = checked
        self.children = children
    }

    init(stringLiteral value: String) {
        self.init(text: value)
    }
}

/// A table column's alignment, from its delimiter cell (`:--`, `:-:`, `--:`).
enum TableAlignment: Equatable {
    case none, left, center, right
}

enum MarkdownBlockParser {
    /// How deep quotes and list items may nest before the rest is plain
    /// text. Each level recurses here and again in the view, on a message
    /// that stays in the transcript, so an uncapped line of a few thousand
    /// `>` would overflow the stack in a view body on every launch (review,
    /// 2026-12-23). Eight is past anything a reply means.
    static let maxDepth = 8

    static func parse(_ source: String) -> [MarkdownBlock] {
        parse(source, depth: 0)
    }

    private static func parse(_ source: String, depth: Int) -> [MarkdownBlock] {
        guard depth < maxDepth else {
            let text = source.trimmingCharacters(in: .whitespacesAndNewlines)
            return text.isEmpty ? [] : [.paragraph(text)]
        }
        var blocks: [MarkdownBlock] = []
        let lines = source.components(separatedBy: "\n")
        var i = 0

        var paragraphLines: [String] = []
        func flushParagraph() {
            guard !paragraphLines.isEmpty else { return }
            let text = paragraphLines.joined(separator: "\n")
            if !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                blocks.append(.paragraph(text))
            }
            paragraphLines.removeAll()
        }

        while i < lines.count {
            let line = lines[i]
            let trimmed = line.trimmingCharacters(in: .whitespaces)

            if trimmed.hasPrefix("```") {
                flushParagraph()
                let language = String(trimmed.dropFirst(3)).trimmingCharacters(in: .whitespaces)
                var codeLines: [String] = []
                i += 1
                while i < lines.count && !lines[i].trimmingCharacters(in: .whitespaces).hasPrefix("```") {
                    codeLines.append(lines[i])
                    i += 1
                }
                // consume the closing fence, if there was one
                if i < lines.count { i += 1 }
                blocks.append(.code(text: codeLines.joined(separator: "\n"), language: language.isEmpty ? nil : language))
                continue
            }

            if let headingMatch = headingLevel(of: trimmed) {
                flushParagraph()
                blocks.append(.heading(level: headingMatch.level, text: headingMatch.text))
                i += 1
                continue
            }

            // CommonMark's setext heading: `===` or `---` directly under
            // paragraph text makes that text a heading, not a rule under it.
            // Three or more, a little stricter than CommonMark's one, so a
            // stray "-" under a line can't promote it.
            if !paragraphLines.isEmpty, let level = setextLevel(of: trimmed) {
                let text = paragraphLines
                    .map { $0.trimmingCharacters(in: .whitespaces) }
                    .joined(separator: "\n")
                paragraphLines.removeAll()
                blocks.append(.heading(level: level, text: text))
                i += 1
                continue
            }

            // Before the list checks: `- - -` and `* * *` would otherwise
            // read as bullets.
            if isRule(trimmed) {
                flushParagraph()
                blocks.append(.rule)
                i += 1
                continue
            }

            // Ends at the first line without a marker: no CommonMark "lazy"
            // continuation, so a quote never swallows the prose after it.
            if isQuoteLine(trimmed) {
                flushParagraph()
                var body: [String] = []
                while i < lines.count, isQuoteLine(lines[i].trimmingCharacters(in: .whitespaces)) {
                    body.append(quoteText(lines[i].trimmingCharacters(in: .whitespaces)))
                    i += 1
                }
                blocks.append(.quote(parse(body.joined(separator: "\n"), depth: depth + 1)))
                continue
            }

            if isBulletLine(trimmed) {
                flushParagraph()
                blocks.append(.bullet(items: listItems(lines, &i, depth: depth, isMarker: isBulletLine, text: bulletText)))
                continue
            }

            if isNumberedLine(trimmed) {
                flushParagraph()
                let start = number(of: trimmed)
                blocks.append(.numbered(start: start, items: listItems(lines, &i, depth: depth, isMarker: isNumberedLine, text: numberedText)))
                continue
            }

            // A table can interrupt a paragraph: its header is the line
            // before the delimiter row, whatever came above it.
            if i + 1 < lines.count, let alignments = tableAlignments(header: line, delimiter: lines[i + 1]) {
                flushParagraph()
                let header = tableCells(line, count: alignments.count)
                var rows: [[String]] = []
                i += 2
                while i < lines.count, isTableRow(lines[i]), !startsOtherBlock(lines[i]) {
                    rows.append(tableCells(lines[i], count: alignments.count))
                    i += 1
                }
                blocks.append(.table(header: header, alignments: alignments, rows: rows))
                continue
            }

            if trimmed.isEmpty {
                flushParagraph()
                i += 1
                continue
            }

            paragraphLines.append(line)
            i += 1
        }

        flushParagraph()
        return blocks
    }

    private static func headingLevel(of line: String) -> (level: Int, text: String)? {
        guard line.hasPrefix("#") else { return nil }
        var level = 0
        var chars = Substring(line)
        while chars.first == "#" && level < 6 {
            level += 1
            chars = chars.dropFirst()
        }
        guard chars.first == " " else { return nil }
        return (level, String(chars.dropFirst()).trimmingCharacters(in: .whitespaces))
    }

    /// The items of the list whose first marker is `lines[i]`, leaving `i`
    /// past its last line. A line indented deeper than that first marker
    /// belongs to the item above it, as do blank lines followed by one; a
    /// marker of the same kind at or left of it is the next item; anything
    /// else ends the list. Indentation is relative, so a sub-list at two
    /// spaces or four both nest.
    ///
    /// An item's indented lines are dedented and split: plain text lines
    /// that come first continue the item's own text ("- a long\n  item"),
    /// and from the first one that starts a block on, they are parsed as
    /// markdown in their own right — the sub-list. The marker line itself is
    /// never re-parsed, so "- 2024. was a year" stays text, not a list.
    private static func listItems(
        _ lines: [String], _ i: inout Int, depth: Int,
        isMarker: (String) -> Bool, text: (String) -> String
    ) -> [MarkdownListItem] {
        let listIndent = indent(of: lines[i])
        var items: [MarkdownListItem] = []

        while i < lines.count {
            let trimmed = lines[i].trimmingCharacters(in: .whitespaces)
            guard indent(of: lines[i]) <= listIndent, isMarker(trimmed), !isRule(trimmed) else { break }
            let (checked, firstLine) = taskBox(text(trimmed))
            var itemLines = [firstLine]
            i += 1

            var body: [String] = []
            while i < lines.count {
                if lines[i].trimmingCharacters(in: .whitespaces).isEmpty {
                    var next = i
                    while next < lines.count, lines[next].trimmingCharacters(in: .whitespaces).isEmpty { next += 1 }
                    guard next < lines.count, indent(of: lines[next]) > listIndent else { break }
                    body.append(contentsOf: lines[i..<next])
                    i = next
                    continue
                }
                guard indent(of: lines[i]) > listIndent else { break }
                body.append(lines[i])
                i += 1
            }

            let bodyIndent = body.filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
                .map(indent(of:)).min() ?? 0
            var rest = body.map { dedent($0, by: bodyIndent) }[...]
            // A table's header line is plain text until the delimiter row
            // under it, so look one line ahead for that too (review,
            // 2026-12-23: a table under an item showed as raw pipes).
            while let line = rest.first,
                  !line.trimmingCharacters(in: .whitespaces).isEmpty, !startsBlock(line),
                  !(rest.count > 1 && tableAlignments(header: line, delimiter: rest[rest.startIndex + 1]) != nil) {
                itemLines.append(line.trimmingCharacters(in: .whitespaces))
                rest = rest.dropFirst()
            }
            items.append(MarkdownListItem(
                text: itemLines.joined(separator: "\n"),
                checked: checked,
                children: rest.isEmpty ? [] : parse(rest.joined(separator: "\n"), depth: depth + 1)
            ))
        }
        return items
    }

    /// Splits a GFM task box off an item's first line: `[x]`/`[X]` is
    /// checked, `[ ]` isn't, and it must be followed by a space or nothing,
    /// so a "[link](…)" item stays text.
    private static func taskBox(_ line: String) -> (Bool?, String) {
        for (box, checked) in [("[x]", true), ("[X]", true), ("[ ]", false)] where line.hasPrefix(box) {
            let rest = line.dropFirst(box.count)
            if rest.isEmpty || rest.first == " " {
                return (checked, rest.trimmingCharacters(in: .whitespaces))
            }
        }
        return (nil, line)
    }

    /// Leading spaces, a tab counting as four, as CommonMark has it.
    private static func indent(of line: String) -> Int {
        var width = 0
        for ch in line {
            if ch == " " { width += 1 } else if ch == "\t" { width += 4 } else { break }
        }
        return width
    }

    private static func dedent(_ line: String, by width: Int) -> String {
        var removed = 0
        var rest = Substring(line)
        while removed < width, let ch = rest.first, ch == " " || ch == "\t" {
            removed += ch == "\t" ? 4 : 1
            rest = rest.dropFirst()
        }
        return String(rest)
    }

    /// Whether `line` opens a block of its own rather than continuing text.
    private static func startsBlock(_ line: String) -> Bool {
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        return startsOtherBlock(line) || isQuoteLine(trimmed) || isRule(trimmed)
    }

    /// Three or more of one of `-`, `*`, `_`, spaces allowed between them.
    private static func isRule(_ line: String) -> Bool {
        let marks = line.filter { $0 != " " && $0 != "\t" }
        guard marks.count >= 3, let first = marks.first, "-*_".contains(first) else { return false }
        return marks.allSatisfy { $0 == first }
    }

    /// 1 for a `===` underline, 2 for `---`; no spaces inside, unlike a rule.
    private static func setextLevel(of line: String) -> Int? {
        guard line.count >= 3 else { return nil }
        if line.allSatisfy({ $0 == "=" }) { return 1 }
        if line.allSatisfy({ $0 == "-" }) { return 2 }
        return nil
    }

    private static func isQuoteLine(_ line: String) -> Bool {
        line.hasPrefix(">")
    }

    /// The line after its `>` and the one optional space that follows it.
    private static func quoteText(_ line: String) -> String {
        let rest = line.dropFirst()
        return String(rest.first == " " ? rest.dropFirst() : rest)
    }

    private static func isBulletLine(_ line: String) -> Bool {
        (line.hasPrefix("- ") || line.hasPrefix("* ") || line.hasPrefix("+ "))
    }

    private static func bulletText(_ line: String) -> String {
        String(line.dropFirst(2)).trimmingCharacters(in: .whitespaces)
    }

    private static func isNumberedLine(_ line: String) -> Bool {
        guard let dotIndex = line.firstIndex(of: ".") else { return false }
        let prefix = line[line.startIndex..<dotIndex]
        return !prefix.isEmpty && prefix.allSatisfy(\.isNumber) && line[dotIndex...].hasPrefix(". ")
    }

    /// Capped at nine digits, CommonMark's own limit, and falls back to 1
    /// past it. Not just tidiness: the renderer adds the item index to this,
    /// and an uncapped "9223372036854775807." would overflow that addition and
    /// trap — in a view body, on a persisted message, so every launch.
    private static func number(of line: String) -> Int {
        guard let dotIndex = line.firstIndex(of: ".") else { return 1 }
        let digits = line[line.startIndex..<dotIndex]
        guard digits.count <= 9 else { return 1 }
        return Int(digits) ?? 1
    }

    /// The column alignments if `header` and `delimiter` open a GFM table:
    /// both contain a pipe, every delimiter cell is dashes with optional
    /// colons, and the counts match. A mismatch is not a table in GFM either —
    /// it stays a paragraph rather than guessing which columns line up.
    private static func tableAlignments(header: String, delimiter: String) -> [TableAlignment]? {
        guard isTableRow(header), isTableRow(delimiter) else { return nil }
        let cells = splitTableRow(delimiter)
        var alignments: [TableAlignment] = []
        for cell in cells {
            let leading = cell.hasPrefix(":")
            let trailing = cell.hasSuffix(":") && cell.count > 1
            let dashes = cell.dropFirst(leading ? 1 : 0).dropLast(trailing ? 1 : 0)
            guard !dashes.isEmpty, dashes.allSatisfy({ $0 == "-" }) else { return nil }
            switch (leading, trailing) {
            case (true, true): alignments.append(.center)
            case (true, false): alignments.append(.left)
            case (false, true): alignments.append(.right)
            case (false, false): alignments.append(.none)
            }
        }
        guard splitTableRow(header).count == alignments.count else { return nil }
        return alignments
    }

    /// A body row is any non-blank line with an unescaped pipe; the table
    /// ends at the first line without one. (GFM keeps going until a blank
    /// line or another block, but a pipeless line is almost always the prose
    /// that follows, and swallowing it into a one-cell row reads worse.)
    private static func isTableRow(_ line: String) -> Bool {
        var escaped = false
        for ch in line {
            if ch == "|" && !escaped { return true }
            escaped = ch == "\\" && !escaped
        }
        return false
    }

    /// A table ends where another block starts, as in GFM, even if that
    /// line has a pipe: "- x | y" straight after a table is a bullet.
    private static func startsOtherBlock(_ line: String) -> Bool {
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        return trimmed.hasPrefix("```") || headingLevel(of: trimmed) != nil
            || isBulletLine(trimmed) || isNumberedLine(trimmed) || isQuoteLine(trimmed)
    }

    /// `row`'s cells padded or cut to `count`.
    private static func tableCells(_ row: String, count: Int) -> [String] {
        let cells = splitTableRow(row)
        return Array(cells.prefix(count)) + Array(repeating: "", count: max(0, count - cells.count))
    }

    /// Splits on unescaped pipes, dropping the optional outer ones, and
    /// unescapes `\|` to a literal pipe in the cell text.
    private static func splitTableRow(_ row: String) -> [String] {
        var cells: [String] = []
        var current = ""
        var escaped = false
        let trimmedRow = row.trimmingCharacters(in: .whitespaces)
        for ch in trimmedRow {
            if escaped {
                // Only `\|` is ours to unescape; any other escape is left
                // for the inline parse.
                if ch != "|" { current.append("\\") }
                current.append(ch)
                escaped = false
            } else if ch == "\\" {
                escaped = true
            } else if ch == "|" {
                cells.append(current)
                current = ""
            } else {
                current.append(ch)
            }
        }
        if escaped { current.append("\\") }
        cells.append(current)
        if trimmedRow.hasPrefix("|") { cells.removeFirst() }
        // A closing pipe leaves an empty last cell; an escaped one (`\|`)
        // doesn't, because it never split.
        if trimmedRow.hasSuffix("|"), cells.last?.isEmpty == true { cells.removeLast() }
        return cells.map { $0.trimmingCharacters(in: .whitespaces) }
    }

    private static func numberedText(_ line: String) -> String {
        guard let dotIndex = line.firstIndex(of: ".") else { return line }
        return String(line[line.index(after: dotIndex)...]).trimmingCharacters(in: .whitespaces)
    }
}

/// Memoizes both halves of rendering a message body, because `body` runs far
/// more often than a message's text changes: `ChatStore.messages` is
/// `@Published`, so every poll tick while a turn is in flight re-evaluates
/// every visible row, and any `ChatView` state write does the same. Before
/// this, each of those re-scanned the whole message *and* rebuilt every
/// inline run through `AttributedString(markdown:)` — a Foundation parse —
/// on the main thread (found on device 2026-09-06: enough main-thread work
/// during a scroll to leave the LazyVStack's rows unlaid-out, so the
/// transcript rendered blank while the scroll indicator still showed a
/// correct content size).
///
/// Keyed by the source text, which is what makes it safe: a streamed reply
/// whose text grows simply misses and re-parses. `NSCache` rather than a
/// dictionary, for the same reason `ChatStore.imageCache` is one — it evicts
/// under memory pressure, which a long transcript's worth of parses would
/// otherwise never do.
///
/// Not `private` only so `MarkdownParseCacheTests` can check that a cache hit
/// still returns what a fresh parse would.
final class MarkdownParseCache {
    static let shared = MarkdownParseCache()

    private final class Box<T> { let value: T; init(_ value: T) { self.value = value } }

    private let blockCache = NSCache<NSString, Box<[MarkdownBlock]>>()
    private let inlineCache = NSCache<NSString, Box<AttributedString?>>()

    func blocks(for text: String) -> [MarkdownBlock] {
        let key = text as NSString
        if let hit = blockCache.object(forKey: key) { return hit.value }
        let parsed = MarkdownBlockParser.parse(text)
        blockCache.setObject(Box(parsed), forKey: key)
        return parsed
    }

    /// Caches the failure too (`nil`), so unparseable text doesn't retry the
    /// throwing initializer on every single body evaluation.
    func inlineAttributed(for raw: String) -> AttributedString? {
        let key = raw as NSString
        if let hit = inlineCache.object(forKey: key) { return hit.value }
        let parsed = Self.parseInline(raw)
        inlineCache.setObject(Box(parsed), forKey: key)
        return parsed
    }

    /// The uncached parse, shared so the streaming path and the cache fill
    /// cannot drift to different `MarkdownParsingOptions`.
    static func parseInline(_ raw: String) -> AttributedString? {
        try? AttributedString(
            markdown: raw,
            options: AttributedString.MarkdownParsingOptions(interpretedSyntax: .inlineOnlyPreservingWhitespace)
        )
    }
}

/// Renders one message body as its parsed markdown blocks.
struct MarkdownMessageView: View {
    let text: String

    /// False for a reply still being streamed. `ChatStore` advances
    /// `streamedText` every 50ms (`policy.partialTextTick`), so a
    /// thirty-second answer renders through ~600 *different* strings, each one
    /// a prefix of the next. Memoizing those would be all cost and no benefit:
    /// a growing string never hits its own earlier entry, so every tick still
    /// parses — and each dead prefix is then retained holding a full parse of
    /// everything before it, which is quadratic in the reply's length for a
    /// value nothing will ever read again. Cache the settled text, which is
    /// what the transcript actually re-renders; parse the moving one.
    var cached = true

    /// Set on a finished reply of Marlow's: its text is then the kind that can
    /// be selected (`ReplyTextView`). Nil draws plain SwiftUI text, which is
    /// what a reply still growing needs, and Mike's own bubbles.
    var actions: ReplyActions? = nil

    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @Environment(\.legibilityWeight) private var legibilityWeight

    private var traits: UITraitCollection {
        UITraitCollection {
            $0.preferredContentSizeCategory = UIContentSizeCategory(dynamicTypeSize)
            $0.legibilityWeight = legibilityWeight == .bold ? .bold : .regular
        }
    }

    /// See `TableCellWidth`. Scaled, so a larger text size wraps at the same
    /// number of words rather than squeezing into a column sized for 17pt.
    @ScaledMetric(relativeTo: .subheadline) private var tableCellMaxWidth: CGFloat = 220

    private var blocks: [MarkdownBlock] {
        cached ? MarkdownParseCache.shared.blocks(for: text) : MarkdownBlockParser.parse(text)
    }

    var body: some View {
        if let actions {
            pieceViews(ReplyPieceCache.shared.pieces(for: text, traits: traits), actions: actions)
        } else {
            VStack(alignment: .leading, spacing: 8) {
                ForEach(Array(blocks.enumerated()), id: \.offset) { _, block in
                    blockView(block)
                }
            }
        }
    }

    /// `AnyView` for `nestedBlocks`' reason: a quote holds more of these.
    private func pieceViews(_ pieces: [ReplyPiece], actions: ReplyActions, spacing: CGFloat = 8) -> AnyView {
        AnyView(
            VStack(alignment: .leading, spacing: spacing) {
                ForEach(Array(pieces.enumerated()), id: \.offset) { _, piece in
                    switch piece {
                    case .text(let text):
                        ReplyTextView(text: text, actions: actions)
                    case .code(let code):
                        codeView { ReplyTextView(text: code, actions: actions, wraps: false) }
                    case .quote(let inner):
                        quoteBar { pieceViews(inner, actions: actions) }
                    case .list(let inner):
                        pieceViews(inner, actions: actions, spacing: 4)
                    case .indented(let indent, let inner):
                        pieceViews(inner, actions: actions, spacing: 4).padding(.leading, indent)
                    case .block(let block):
                        blockView(block).contextMenu { WholeReplyMenu(actions: actions) }
                    }
                }
            }
        )
    }

    private func codeView(@ViewBuilder _ code: () -> some View) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            code().padding(8)
        }
        .background(Color(.tertiarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 8))
    }

    @ViewBuilder
    private func blockView(_ block: MarkdownBlock) -> some View {
        switch block {
        // `fixedSize(vertical:)` on both, for the reason `listItem` gives:
        // inside a quote, a paragraph showed one line and "…" on Mike's
        // phone (2026-12-23) while the same text wrapped on the simulator.
        // Top-level paragraphs never showed it, but a block can't know
        // whether it's nested, and the text's own height is always right.
        case .heading(let level, let text):
            inlineText(text)
                .font(headingFont(level))
                .fixedSize(horizontal: false, vertical: true)

        case .paragraph(let text):
            inlineText(text)
                .fixedSize(horizontal: false, vertical: true)

        case .bullet(let items):
            VStack(alignment: .leading, spacing: 4) {
                ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                    listItem(marker: "\u{2022}", item: item)
                }
            }

        case .numbered(let start, let items):
            VStack(alignment: .leading, spacing: 4) {
                ForEach(Array(items.enumerated()), id: \.offset) { index, item in
                    listItem(marker: "\(start + index).", item: item)
                }
            }

        case .code(let code, _):
            codeView {
                Text(code)
                    .font(.system(.footnote, design: .monospaced))
                    .textSelection(.enabled)
            }

        case .table(let header, let alignments, let rows):
            tableView(header: header, alignments: alignments, rows: rows)

        case .quote(let inner):
            quoteView(inner)

        case .rule:
            Divider()
                .padding(.vertical, 4)
        }
    }

    /// Blocks inside a block: a quote's body, a list item's sub-list.
    /// `AnyView` because this recurses through `blockView`, and an opaque
    /// type can't contain itself.
    private func nestedBlocks(_ inner: [MarkdownBlock], spacing: CGFloat) -> AnyView {
        AnyView(
            VStack(alignment: .leading, spacing: spacing) {
                ForEach(Array(inner.enumerated()), id: \.offset) { _, block in
                    blockView(block)
                }
            }
        )
    }

    /// A bar down the leading edge and secondary text, as the web client
    /// draws it.
    private func quoteView(_ inner: [MarkdownBlock]) -> some View {
        quoteBar { nestedBlocks(inner, spacing: 8).foregroundStyle(.secondary) }
    }

    private func quoteBar(@ViewBuilder _ inner: () -> some View) -> some View {
        inner()
            .padding(.leading, 10)
            .frame(maxWidth: .infinity, alignment: .leading)
            .overlay(alignment: .leading) {
                RoundedRectangle(cornerRadius: 1.5)
                    .fill(Color(.separator))
                    .frame(width: 3)
            }
    }

    /// A `Grid`, so every cell in a column shares its width, inside its own
    /// horizontal scroll like fenced code: a table wider than the bubble
    /// scrolls instead of squeezing every column to a word per line. Each
    /// cell wraps at `tableCellMaxWidth`, so one long note can't stretch its
    /// column (and the scroll) to a paragraph's length on a single line.
    private func tableView(header: [String], alignments: [TableAlignment], rows: [[String]]) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            Grid(alignment: .topLeading, horizontalSpacing: 0, verticalSpacing: 0) {
                GridRow {
                    ForEach(Array(header.enumerated()), id: \.offset) { column, cell in
                        tableCell(cell, alignment: alignments[column], isHeader: true)
                    }
                }
                ForEach(Array(rows.enumerated()), id: \.offset) { _, row in
                    Divider()
                    GridRow {
                        ForEach(Array(row.enumerated()), id: \.offset) { column, cell in
                            tableCell(cell, alignment: alignments[column], isHeader: false)
                        }
                    }
                }
            }
            .font(.subheadline)
            // Its ideal height, no more. The header cells are flexible
            // vertically (below), and without this the grid hands them any
            // height the scroll view offers — a header row twice too tall.
            .fixedSize(horizontal: false, vertical: true)
            // Clip first, then stroke: the other way round the clip takes
            // the stroke's outer half.
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color(.separator)))
            // Room for the stroke, which the scroll view would otherwise clip.
            .padding(1)
        }
    }

    /// The header's tint fills the whole cell, not just its text, because
    /// the cell is flexible both ways: the grid stretches it to its column's
    /// width and its row's height.
    private func tableCell(_ raw: String, alignment: TableAlignment, isHeader: Bool) -> some View {
        TableCellWidth(max: tableCellMaxWidth) {
            inlineText(raw)
                .fontWeight(isHeader ? .semibold : nil)
                .multilineTextAlignment(alignment.textAlignment)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 6)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: alignment.frameAlignment)
        // A `Rectangle` rather than `.background(Color)`: that's the
        // ShapeStyle overload, which on iOS 26 rounds the tint to the
        // bubble's container shape — a rounded corner on every header cell.
        .background { Rectangle().fill(isHeader ? Color(.tertiarySystemBackground) : Color.clear) }
    }

    /// A list item's text sits beside its marker in an HStack, and that is
    /// what truncated items with "…" instead of wrapping (Mike's screenshot,
    /// 2026-09-21) while paragraphs — direct children of the VStack — wrapped
    /// fine. An HStack sizes its children with the width it has left after
    /// the others, and inside the transcript's lazy stack the row's height can
    /// be settled at a width the text then doesn't get, leaving it one line
    /// tall. `fixedSize(vertical:)` makes the text always take the height its
    /// wrapped lines need; the marker is fixed both ways so it can neither be
    /// squeezed nor wrap its own "10." onto two lines.
    ///
    /// A sub-list sits under the item's text, in the same column, so it
    /// indents by the marker's width at every level.
    private func listItem(marker: String, item: MarkdownListItem) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) {
            // A task item's box stands in for its bullet or number, as the
            // web client draws it (list-style: none).
            if let checked = item.checked {
                Image(systemName: checked ? "checkmark.square.fill" : "square")
                    .foregroundStyle(checked ? Color.accentColor : Color.secondary)
                    .accessibilityLabel(checked ? "Done" : "Not done")
                    .fixedSize()
            } else {
                Text(marker)
                    .fixedSize()
            }
            VStack(alignment: .leading, spacing: 4) {
                inlineText(item.text)
                    .fixedSize(horizontal: false, vertical: true)
                if !item.children.isEmpty {
                    nestedBlocks(item.children, spacing: 4)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func inlineText(_ raw: String) -> Text {
        if let attributed = cached
            ? MarkdownParseCache.shared.inlineAttributed(for: raw)
            : MarkdownParseCache.parseInline(raw) {
            return Text(attributed)
        }
        return Text(raw)
    }

    private func headingFont(_ level: Int) -> Font {
        switch level {
        case 1: return .title2.bold()
        case 2: return .title3.bold()
        default: return .headline
        }
    }
}

/// Caps the width a table cell's text is offered. Inside a horizontal scroll
/// the grid proposes no width at all, so the text would take its one-line
/// ideal — and `.frame(maxWidth:)` doesn't help, because it passes the nil
/// proposal through and only clamps the result, leaving the text unwrapped
/// and overflowing its frame. This offers at most `max`, so text that fits
/// keeps its natural width and longer text wraps.
private struct TableCellWidth: Layout {
    let max: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = min(proposal.width ?? max, max)
        return subviews.first?.sizeThatFits(ProposedViewSize(width: width, height: nil)) ?? .zero
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        subviews.first?.place(at: bounds.origin, proposal: ProposedViewSize(bounds.size))
    }
}

private extension TableAlignment {
    var textAlignment: TextAlignment {
        switch self {
        case .none, .left: .leading
        case .center: .center
        case .right: .trailing
        }
    }

    var frameAlignment: Alignment {
        switch self {
        case .none, .left: .topLeading
        case .center: .top
        case .right: .topTrailing
        }
    }
}
