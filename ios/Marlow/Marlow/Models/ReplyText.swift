import UIKit

/// A piece of a reply as the selectable text view draws it
/// (docs/tasks/quote-reply.md).
enum ReplySegment: Equatable {
    /// Consecutive headings, paragraphs and lists: one text, so a selection
    /// runs across all of them.
    case prose([MarkdownBlock])
    /// Code, a table, a quote or a rule, which scroll or draw something text
    /// can't. A selection ends at one.
    case block(MarkdownBlock)
}

/// Marlow's markdown as attributed text. SwiftUI's `Text` can't do this job:
/// on iOS its `.textSelection` offers the whole string or nothing, with no
/// handles and no place to add Reply. `MarkdownMessageView` still draws a reply
/// while it streams, so the metrics here copy its: a difference is a jump as
/// the reply finishes (`settlingDoesNotMoveIt`).
enum ReplyText {
    /// On a list marker and the tab after it, whose tab is layout, not text.
    static let marker = NSAttributedString.Key("marlow.listMarker")

    static func segments(_ blocks: [MarkdownBlock]) -> [ReplySegment] {
        var segments: [ReplySegment] = []
        for block in blocks {
            guard isProse(block) else {
                segments.append(.block(block))
                continue
            }
            if case .prose(let run) = segments.last {
                segments[segments.count - 1] = .prose(run + [block])
            } else {
                segments.append(.prose([block]))
            }
        }
        return segments
    }

    static func isProse(_ block: MarkdownBlock) -> Bool {
        switch block {
        case .heading, .paragraph: true
        case .bullet(let items), .numbered(_, let items): items.allSatisfy { $0.children.allSatisfy(isProse) }
        case .code, .table, .quote, .rule: false
        }
    }

    static func attributed(
        _ blocks: [MarkdownBlock], traits: UITraitCollection, color: UIColor = .label, gap: CGFloat = 8
    ) -> NSAttributedString {
        var builder = Builder(traits: traits, color: color)
        builder.add(blocks, indent: 0, gap: gap)
        return builder.text()
    }

    /// How far in a list item's words start, and so whatever sits under it.
    static func textIndent(marker: String, checked: Bool?, traits: UITraitCollection) -> CGFloat {
        let builder = Builder(traits: traits, color: .label)
        return builder.textIndent(after: builder.mark(marker, checked: checked))
    }

    static func code(_ code: String, traits: UITraitCollection) -> NSAttributedString {
        let size = UIFont.preferredFont(forTextStyle: .footnote, compatibleWith: traits).pointSize
        return NSAttributedString(string: code, attributes: [
            .font: UIFont.monospacedSystemFont(ofSize: size, weight: .regular), .foregroundColor: UIColor.label,
        ])
    }

    /// The blank a text view leaves under a line for the next one. SwiftUI's
    /// `Text` leaves it out after its last line, and each paragraph there is its
    /// own `Text`, so paragraph gaps and the view's height both take it off
    /// (measured 2027-01-02: 22pt a line in both, and 1.7 less at the end of
    /// each `Text`).
    static func leading(at index: Int, of text: NSAttributedString) -> CGFloat {
        guard index >= 0, index < text.length else { return 0 }
        return (text.attribute(.font, at: index, effectiveRange: nil) as? UIFont)?.leading ?? 0
    }

    /// A selection as plain text, for quoting: a list marker reads "1. ", a
    /// task's box is left out, and a line break is an ordinary one.
    static func words(in text: NSAttributedString, range: NSRange) -> String {
        plain(text, range: range).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// The same untrimmed, for Copy: code keeps its indentation.
    static func plain(_ text: NSAttributedString, range: NSRange) -> String {
        var plain = ""
        text.enumerateAttribute(marker, in: range) { isMarker, run, _ in
            let piece = (text.string as NSString).substring(with: run)
            plain += isMarker == nil
                ? piece.replacingOccurrences(of: "\u{2028}", with: "\n")
                : piece.replacingOccurrences(of: "\u{FFFC}\t", with: "")
                    .replacingOccurrences(of: "\u{FFFC}", with: "")
                    .replacingOccurrences(of: "\t", with: " ")
        }
        return plain
    }

    private struct Builder {
        let traits: UITraitCollection
        let color: UIColor
        private var lines: [(text: NSMutableAttributedString, style: NSMutableParagraphStyle)] = []

        init(traits: UITraitCollection, color: UIColor) {
            self.traits = traits
            self.color = color
        }

        private var body: UIFont { .preferredFont(forTextStyle: .body, compatibleWith: traits) }

        /// `gap` is the space between these blocks, as the `VStack`s have it.
        mutating func add(_ blocks: [MarkdownBlock], indent: CGFloat, gap: CGFloat) {
            for (index, block) in blocks.enumerated() {
                switch block {
                case .heading(let level, let text): line(inline(text, font: headingFont(level)), indent: indent)
                case .paragraph(let text): line(inline(text, font: body), indent: indent)
                case .bullet(let items): add(items, indent: indent) { _ in "\u{2022}" }
                case .numbered(let start, let items): add(items, indent: indent) { "\(start + $0)." }
                case .code, .table, .quote, .rule: break
                }
                if index < blocks.count - 1 { lines.last?.style.paragraphSpacing = gap }
            }
        }

        private mutating func add(_ items: [MarkdownListItem], indent: CGFloat, marker: (Int) -> String) {
            for (index, item) in items.enumerated() {
                let mark = mark(marker(index), checked: item.checked)
                let text = NSMutableAttributedString(attributedString: mark)
                text.append(NSAttributedString(string: "\t", attributes: [.font: body]))
                text.addAttribute(ReplyText.marker, value: true, range: NSRange(location: 0, length: text.length))
                if item.checked == nil {
                    text.addAttribute(.foregroundColor, value: color, range: NSRange(location: 0, length: text.length))
                }
                text.append(inline(item.text, font: body))
                let textIndent = indent + textIndent(after: mark)
                line(text, indent: indent, textIndent: textIndent)
                if !item.children.isEmpty {
                    lines.last?.style.paragraphSpacing = 4
                    add(item.children, indent: textIndent, gap: 4)
                }
                if index < items.count - 1 { lines.last?.style.paragraphSpacing = 4 }
            }
        }

        func mark(_ marker: String, checked: Bool?) -> NSAttributedString {
            checked.map(box) ?? NSAttributedString(string: marker, attributes: [.font: body])
        }

        func textIndent(after mark: NSAttributedString) -> CGFloat { ceil(mark.size().width) + 6 }

        private mutating func line(_ text: NSMutableAttributedString, indent: CGFloat, textIndent: CGFloat? = nil) {
            let style = NSMutableParagraphStyle()
            style.firstLineHeadIndent = indent
            style.headIndent = textIndent ?? indent
            if let textIndent { style.tabStops = [NSTextTab(textAlignment: .natural, location: textIndent)] }
            lines.append((text, style))
        }

        func text() -> NSAttributedString {
            let whole = NSMutableAttributedString()
            for (index, line) in lines.enumerated() {
                if index < lines.count - 1 {
                    let end = line.text.length > 0 ? line.text.attributes(at: line.text.length - 1, effectiveRange: nil) : [.font: body]
                    line.text.append(NSAttributedString(string: "\n", attributes: [.font: end[.font] ?? body]))
                }
                if line.style.paragraphSpacing > 0 {
                    line.style.paragraphSpacing -= ReplyText.leading(at: line.text.length - 1, of: line.text)
                }
                line.text.addAttribute(
                    .paragraphStyle, value: line.style, range: NSRange(location: 0, length: line.text.length)
                )
                whole.append(line.text)
            }
            return whole
        }

        private func headingFont(_ level: Int) -> UIFont {
            let style: UIFont.TextStyle = switch level {
            case 1: .title2
            case 2: .title3
            default: .headline
            }
            return with(.traitBold, .preferredFont(forTextStyle: style, compatibleWith: traits))
        }

        private func with(_ trait: UIFontDescriptor.SymbolicTraits, _ font: UIFont) -> UIFont {
            let traits = font.fontDescriptor.symbolicTraits.union(trait)
            return font.fontDescriptor.withSymbolicTraits(traits).map { UIFont(descriptor: $0, size: 0) } ?? font
        }

        private func inline(_ raw: String, font: UIFont) -> NSMutableAttributedString {
            let text = NSMutableAttributedString()
            guard let parsed = MarkdownParseCache.shared.inlineAttributed(for: raw) else {
                text.append(piece(raw, font: font))
                return text
            }
            for run in parsed.runs {
                let intent = run.inlinePresentationIntent ?? []
                var runFont = font
                if intent.contains(.code) { runFont = .monospacedSystemFont(ofSize: font.pointSize, weight: .regular) }
                if intent.contains(.stronglyEmphasized) { runFont = with(.traitBold, runFont) }
                if intent.contains(.emphasized) { runFont = with(.traitItalic, runFont) }
                let words = piece(String(parsed[run.range].characters), font: runFont)
                let all = NSRange(location: 0, length: words.length)
                if intent.contains(.strikethrough) {
                    words.addAttribute(.strikethroughStyle, value: NSUnderlineStyle.single.rawValue, range: all)
                }
                if let link = run.link { words.addAttribute(.link, value: link, range: all) }
                text.append(words)
            }
            return text
        }

        /// A line break inside a paragraph is a line separator, so it gets no
        /// paragraph spacing.
        private func piece(_ words: String, font: UIFont) -> NSMutableAttributedString {
            NSMutableAttributedString(
                string: words.replacingOccurrences(of: "\n", with: "\u{2028}"),
                attributes: [.font: font, .foregroundColor: color]
            )
        }

        private func box(_ checked: Bool) -> NSAttributedString {
            let tint = checked ? UIColor(named: "AccentColor") ?? .systemBlue : .secondaryLabel
            let image = UIImage(
                systemName: checked ? "checkmark.square.fill" : "square", withConfiguration: UIImage.SymbolConfiguration(font: body)
            )?.withTintColor(tint, renderingMode: .alwaysOriginal)
            let attachment = NSTextAttachment()
            attachment.image = image
            attachment.accessibilityLabel = checked ? "Done" : "Not done"
            let text = NSMutableAttributedString(attachment: attachment)
            text.addAttribute(.font, value: body, range: NSRange(location: 0, length: text.length))
            return text
        }
    }
}

/// A reply's pieces, ready to draw.
enum ReplyPiece {
    case text(NSAttributedString)
    case code(NSAttributedString)
    case quote([ReplyPiece])
    /// A list with something in it that isn't text: its items' text, and what
    /// sits under them.
    case list([ReplyPiece])
    case indented(CGFloat, [ReplyPiece])
    case block(MarkdownBlock)
}

/// Built once per reply and text size, for `MarkdownParseCache`'s reason: a
/// poll tick re-evaluates every row. The same objects coming back is also how
/// the text view knows nothing changed, and keeps the reader's selection.
final class ReplyPieceCache {
    static let shared = ReplyPieceCache()

    private final class Box { let pieces: [ReplyPiece]; init(_ pieces: [ReplyPiece]) { self.pieces = pieces } }
    private let cache = NSCache<NSString, Box>()

    func pieces(for text: String, traits: UITraitCollection) -> [ReplyPiece] {
        let key = "\(traits.preferredContentSizeCategory.rawValue)|\(traits.legibilityWeight.rawValue)|\(text)" as NSString
        if let hit = cache.object(forKey: key) { return hit.pieces }
        let pieces = Self.pieces(MarkdownParseCache.shared.blocks(for: text), traits: traits, color: .label)
        cache.setObject(Box(pieces), forKey: key)
        return pieces
    }

    /// `gap` is what the view puts between these pieces.
    private static func pieces(
        _ blocks: [MarkdownBlock], traits: UITraitCollection, color: UIColor, gap: CGFloat = 8
    ) -> [ReplyPiece] {
        ReplyText.segments(blocks).map { segment in
            switch segment {
            case .prose(let prose): .text(ReplyText.attributed(prose, traits: traits, color: color, gap: gap))
            case .block(.code(let code, _)): .code(ReplyText.code(code, traits: traits))
            case .block(.quote(let inner)): .quote(pieces(inner, traits: traits, color: .secondaryLabel))
            case .block(.bullet(let items)):
                .list(list(items, marker: { _ in "\u{2022}" }, traits: traits, color: color) { _, run in .bullet(items: run) })
            case .block(.numbered(let start, let items)):
                .list(list(items, marker: { "\(start + $0)." }, traits: traits, color: color) { first, run in
                    .numbered(start: start + first, items: run)
                })
            case .block(let block): .block(block)
            }
        }
    }

    /// A list cut at each thing in it that isn't text, so one command under a
    /// step doesn't leave the whole list unselectable.
    private static func list(
        _ items: [MarkdownListItem], marker: (Int) -> String, traits: UITraitCollection, color: UIColor,
        block: (_ first: Int, _ run: [MarkdownListItem]) -> MarkdownBlock
    ) -> [ReplyPiece] {
        var pieces: [ReplyPiece] = []
        var run: [MarkdownListItem] = []
        func flush(before next: Int) {
            guard !run.isEmpty else { return }
            pieces.append(.text(ReplyText.attributed([block(next - run.count, run)], traits: traits, color: color)))
            run = []
        }
        for (index, item) in items.enumerated() {
            guard let cut = item.children.firstIndex(where: { !ReplyText.isProse($0) }) else {
                run.append(item)
                continue
            }
            var head = item
            head.children = Array(item.children[..<cut])
            run.append(head)
            flush(before: index + 1)
            let indent = ReplyText.textIndent(marker: marker(index), checked: item.checked, traits: traits)
            let under = Self.pieces(Array(item.children[cut...]), traits: traits, color: color, gap: 4)
            pieces.append(.indented(indent, under))
        }
        flush(before: items.count)
        return pieces
    }
}
