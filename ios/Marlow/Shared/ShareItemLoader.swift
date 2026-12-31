import Foundation
import UniformTypeIdentifiers

/// Turns what a share sheet hands over into staged tiles and a caption, and
/// what is dropped on the chat (`ChatDrop`) into the same.
///
/// **A share is loaded one item at a time, each consumed as it arrives.** A share
/// extension runs in about 120MB (checked on no device yet; it is Apple's
/// documented order of magnitude), so a photo is downscaled the moment its
/// file is available and the original dropped before the next one is asked
/// for. Holding six raw 12MP photos would be the whole budget.
///
/// What each provider is:
///
/// - **an image**: the photo path, whatever it is registered as;
/// - **a web URL** (a Safari page): the URL goes in the caption, for Marlow to
///   fetch. It is not a file;
/// - **plain text** (a selection): the caption. A text *file* is also
///   `public.plain-text`, but it arrives with a name, which a selection does
///   not have, so a named one is a file;
/// - **anything else**: a file, whatever its type. The server reads it, or
///   labels it "a type you can't read".
enum ShareItemLoader {
    @MainActor
    static func load(_ providers: [NSItemProvider], into model: ShareModel) async {
        for provider in providers {
            // Past the cap nothing more is read at all: the cheapest way to
            // refuse is not to load it.
            guard model.staged.count < AttachmentLimits.maxItems else {
                model.notice = StagedAttachments.Refusal.tooMany.notice
                return
            }
            switch await begin(provider)() {
            case .text(let text): model.addToCaption(text)
            case .attachment(let outcome): model.stage(outcome)
            case nil: break
            }
        }
    }

    enum Loaded: Equatable, Sendable {
        case text(String)
        case attachment(AttachmentIntake.Outcome)
    }

    /// What `begin` started; await it for the result.
    typealias Load = @Sendable () async -> Loaded?

    /// Starts loading now, before anything is awaited: iPadOS lets a dropped
    /// item go once the drop has been handled, unless its load has begun.
    static func begin(_ provider: NSItemProvider) -> Load {
        isWords(provider) ? beginWords(provider) : beginAttachment(provider)
    }

    /// Everything dropped on the chat at once, up to the `room` left in the
    /// tray. Words take none.
    static func beginDrop(_ providers: [NSItemProvider], room: Int) -> (loads: [Load], leftSomeOut: Bool) {
        var room = room
        var leftSomeOut = false
        var loads: [Load] = []
        for provider in providers {
            if !isWords(provider) {
                guard room > 0 else {
                    leftSomeOut = true
                    continue
                }
                room -= 1
            }
            loads.append(begin(provider))
        }
        return (loads, leftSomeOut)
    }

    // MARK: - Words: a URL or some text

    private static func isWords(_ provider: NSItemProvider) -> Bool {
        let isFile = provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier)
            || provider.hasItemConformingToTypeIdentifier(UTType.image.identifier)
        guard !isFile else { return false }
        return provider.hasItemConformingToTypeIdentifier(UTType.url.identifier)
            || (provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier) && provider.suggestedName == nil)
    }

    private static func beginWords(_ provider: NSItemProvider) -> Load {
        let (words, arrived) = AsyncStream.makeStream(of: String?.self)
        if provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) {
            _ = provider.loadObject(ofClass: URL.self) { url, _ in arrived.yield(url?.absoluteString) }
        } else {
            _ = provider.loadObject(ofClass: NSString.self) { text, _ in arrived.yield(text as? String) }
        }
        return {
            if let words = await first(of: words) { return .text(words) }
            // Whatever else the item is. Late for a drop, which may have let it
            // go, but then it comes back unreadable and a notice says so.
            return await beginAttachment(provider)() ?? .attachment(.unreadable)
        }
    }

    // MARK: - Attachment: a photo or a file

    private static func beginAttachment(_ provider: NSItemProvider) -> Load {
        guard let typeIdentifier = representation(of: provider) else { return { nil } }
        let name = beginName(of: provider)
        let (copies, arrived) = AsyncStream.makeStream(of: URL?.self)
        _ = provider.loadFileRepresentation(forTypeIdentifier: typeIdentifier) { url, _ in
            // The system deletes the file when this returns, and the name may
            // not have arrived yet, so it is copied (on APFS, a clone: no bytes
            // are read) and read below.
            arrived.yield(url.flatMap(keep))
        }
        return {
            guard let copy = await first(of: copies) else { return .attachment(.unreadable) }
            defer { try? FileManager.default.removeItem(at: copy.deletingLastPathComponent()) }
            var name = await name()
            // A suggested name usually has no extension; the copy has one.
            if let suggested = name, (suggested as NSString).pathExtension.isEmpty, !copy.pathExtension.isEmpty {
                name = suggested + "." + copy.pathExtension
            }
            // `read` downscales a photo straight from the file, so the original
            // is never held whole.
            return .attachment(AttachmentIntake.read(fileAt: copy, name: name))
        }
    }

    private static func keep(_ url: URL) -> URL? {
        let folder = FileManager.default.temporaryDirectory
            .appendingPathComponent("incoming-\(UUID().uuidString)", isDirectory: true)
        let copy = folder.appendingPathComponent(url.lastPathComponent)
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try FileManager.default.copyItem(at: url, to: copy)
            return copy
        } catch {
            try? FileManager.default.removeItem(at: folder)
            return nil
        }
    }

    private static func first<T: Sendable>(of stream: AsyncStream<T?>) async -> T? {
        for await value in stream { return value }
        return nil
    }

    /// The user's name for the file. `loadFileRepresentation` hands over a temp
    /// copy named for the TYPE ("PDF document.pdf"), not for the file, so the
    /// name comes from the file's own URL when the provider has one, and from
    /// its suggested name otherwise. Nil falls back to the copy's name.
    private static func beginName(of provider: NSItemProvider) -> @Sendable () async -> String? {
        let suggested = provider.suggestedName.flatMap { $0.isEmpty ? nil : $0 }
        guard provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) else { return { suggested } }
        let (urls, arrived) = AsyncStream.makeStream(of: URL?.self)
        _ = provider.loadObject(ofClass: URL.self) { url, _ in arrived.yield(url) }
        return {
            if let name = await first(of: urls)?.lastPathComponent, !name.isEmpty { return name }
            return suggested
        }
    }

    /// The registered type to ask for: an image's own, otherwise the most
    /// specific data type, otherwise any item. Never a type list: whatever is
    /// registered is taken, in the provider's own order.
    private static func representation(of provider: NSItemProvider) -> String? {
        // A file's `public.file-url` representation is the URL as text, not
        // the file: it is the last resort, behind the file's own type.
        let all = provider.registeredTypeIdentifiers
        let registered = all.filter { UTType($0)?.conforms(to: .url) != true }
        func first(conformingTo parent: UTType) -> String? {
            registered.first { UTType($0)?.conforms(to: parent) == true }
        }
        return first(conformingTo: .image) ?? first(conformingTo: .data) ?? first(conformingTo: .item)
            ?? registered.first ?? all.first
    }
}
