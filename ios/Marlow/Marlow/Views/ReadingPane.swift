import QuickLook
import SwiftUI

/// Something to read beside the chat (docs/tasks/ipad.md, part 4).
enum Reading: Hashable {
    /// A message's downloaded photos, and the one tapped.
    case photos([URL], start: URL)
    case file(URL, name: String)
    case reply(id: UUID, text: String)

    var title: String {
        switch self {
        case .photos(let urls, _): return urls.count > 1 ? "Photos" : "Photo"
        case .file(_, let name): return name
        case .reply: return "Reply"
        }
    }

    fileprivate var urls: [URL] {
        switch self {
        case .photos(let urls, _): return urls
        case .file(let url, _): return [url]
        case .reply: return []
        }
    }

    fileprivate var start: URL? {
        switch self {
        case .photos(_, let start): return start
        case .file(let url, _): return url
        case .reply: return nil
        }
    }
}

/// Beside the chat, or a sheet if the window has since been made too narrow.
struct ReadingPane: View {
    let reading: Reading
    /// The full-screen viewer opened over the chat, or closed.
    let onPreview: (Bool) -> Void
    @Environment(\.panelDock) private var dock
    @State private var viewer = QuickLookViewer.Handle()
    @State private var fullScreen: URL?

    var body: some View {
        NavigationStack {
            content
                .navigationTitle(reading.title)
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    if let start = reading.start {
                        ToolbarItem(placement: .topBarLeading) {
                            Button {
                                fullScreen = viewer.current ?? start
                            } label: {
                                Image(systemName: "arrow.up.left.and.arrow.down.right")
                            }
                            .accessibilityLabel("Full screen")
                        }
                    }
                    ToolbarItem(placement: .topBarTrailing) { PanelCloseButton() }
                }
        }
        // The full-screen viewer is also where Share is.
        .quickLookPreview($fullScreen, in: reading.urls)
        .onChange(of: fullScreen != nil) { _, open in onPreview(open) }
        .onDisappear { onPreview(false) }
        .onChange(of: dock?.isCovered) { _, covered in
            if covered == true { fullScreen = nil }
        }
    }

    @ViewBuilder private var content: some View {
        switch reading {
        case .photos, .file:
            QuickLookViewer(urls: reading.urls, start: reading.start, handle: viewer)
                .ignoresSafeArea(edges: .bottom)
        case .reply(_, let text):
            ScrollView {
                MarkdownMessageView(text: text)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding()
            }
        }
    }
}

/// The system's file viewer, in place rather than over everything as
/// `.quickLookPreview` puts it. Swipes between several.
private struct QuickLookViewer: UIViewControllerRepresentable {
    let urls: [URL]
    let start: URL?
    let handle: Handle

    /// Lets the pane ask which photo has been swiped to.
    final class Handle {
        fileprivate weak var controller: QLPreviewController?
        fileprivate var urls: [URL] = []

        var current: URL? {
            guard let index = controller?.currentPreviewItemIndex, urls.indices.contains(index) else { return nil }
            return urls[index]
        }
    }

    final class Source: NSObject, QLPreviewControllerDataSource {
        var urls: [URL]
        init(urls: [URL]) { self.urls = urls }
        func numberOfPreviewItems(in controller: QLPreviewController) -> Int { urls.count }
        func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> any QLPreviewItem {
            urls[index] as NSURL
        }
    }

    func makeCoordinator() -> Source { Source(urls: urls) }

    func makeUIViewController(context: Context) -> QLPreviewController {
        let controller = QLPreviewController()
        controller.dataSource = context.coordinator
        show(in: controller)
        return controller
    }

    func updateUIViewController(_ controller: QLPreviewController, context: Context) {}

    private func show(in controller: QLPreviewController) {
        controller.currentPreviewItemIndex = start.flatMap(urls.firstIndex) ?? 0
        handle.controller = controller
        handle.urls = urls
    }
}
