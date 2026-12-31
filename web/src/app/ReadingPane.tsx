// A photo, a text file or a reply beside the chat (docs/tasks/ipad.md, part 4),
// where the window docks panels. Narrower, photos and files open as they always
// did. iOS: `ReadingPane.swift`, which shows PDFs and Office files too; here
// those still download, since the page's CSP blocks the browser's PDF viewer
// (lib/openAttachment.ts).
import { createContext, useEffect, useState } from "react";
import type { ChatStore } from "../lib/chatStore";
import { browserOpenDeps, openAttachment, OPEN_FAILED } from "../lib/openAttachment";
import { SettledMarkdown } from "../markdown/Markdown";
import { Sheet, SheetClose } from "./Dock";
import { useImageUrl } from "./hooks";
import { PhotoViewer } from "./PhotoViewer";

export type Reading =
  | { kind: "photos"; keys: string[]; start: string }
  | { kind: "text"; file: { id: string; mime: string; name: string | null } }
  | { kind: "reply"; id: string; text: string };

/** Opens something beside the chat; null where there is no room. */
export const ReadingContext = createContext<((r: Reading) => void) | null>(null);

/** Enough to read; a log can be 20MB, and a tab copes with that better. */
const TEXT_LIMIT = 256 * 1024;

export function ReadingPane({ reading, store, onClose }: { reading: Reading; store: ChatStore; onClose: () => void }) {
  return (
    <Sheet panel="reading" label="Reading">
      {reading.kind === "photos" && <Photos key={reading.start} {...reading} store={store} onClose={onClose} />}
      {reading.kind === "text" && <TextFile key={reading.file.id} file={reading.file} store={store} onClose={onClose} />}
      {reading.kind === "reply" && (
        <>
          <Header title="Reply" onClose={onClose} />
          <div className="sheet-body reading-reply" key={reading.id}>
            <SettledMarkdown text={reading.text} />
          </div>
        </>
      )}
    </Sheet>
  );
}

function Header({ title, action, onClose }: { title: string; action?: { label: string; run: () => void }; onClose: () => void }) {
  return (
    <header className="sheet-header reading-header">
      <h2 title={title}>{title}</h2>
      {action && (
        <button type="button" onClick={action.run}>
          {action.label}
        </button>
      )}
      <SheetClose onClose={onClose} />
    </header>
  );
}

function Photos({ keys, start, store, onClose }: { keys: string[]; start: string; store: ChatStore; onClose: () => void }) {
  const [index, setIndex] = useState(() => Math.max(0, keys.indexOf(start)));
  const [full, setFull] = useState(false);
  const url = useImageUrl(store, keys[index]);
  const count = keys.length;
  return (
    <>
      <Header
        title={count > 1 ? `Photo ${index + 1} of ${count}` : "Photo"}
        action={{ label: "Full screen", run: () => setFull(true) }}
        onClose={onClose}
      />
      <div className="reading-photo">
        {url && <img src={url} alt={count > 1 ? `Photo ${index + 1} of ${count}` : "Photo"} />}
      </div>
      {count > 1 && (
        <div className="reading-steps">
          <button type="button" aria-label="Previous photo" disabled={index === 0} onClick={() => setIndex(index - 1)}>
            ‹
          </button>
          <button type="button" aria-label="Next photo" disabled={index === count - 1} onClick={() => setIndex(index + 1)}>
            ›
          </button>
        </div>
      )}
      {full && <PhotoViewer store={store} keys={keys} start={keys[index]} onClose={() => setFull(false)} />}
    </>
  );
}

/** Shown as text whatever it holds: React escapes it, so a web page someone
 * saved as text is its source, never a page with this one's token. */
function TextFile({
  file,
  store,
  onClose,
}: {
  file: { id: string; mime: string; name: string | null };
  store: ChatStore;
  onClose: () => void;
}) {
  const [text, setText] = useState<string | null>(null);
  const [cut, setCut] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    store
      .fetchFile(file.id)
      .then(async (blob) => {
        const words = await blob.slice(0, TEXT_LIMIT).text();
        if (!live) return;
        setText(words);
        setCut(blob.size > TEXT_LIMIT);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [store, file.id]);
  return (
    <>
      <Header
        title={file.name ?? "File"}
        action={{
          label: "Open in new tab",
          run: () =>
            void openAttachment(file, browserOpenDeps((id) => store.fetchFile(id), (m) => store.showNotice(m))),
        }}
        onClose={onClose}
      />
      <div className="sheet-body">
        {failed && <p className="sheet-empty">{OPEN_FAILED}</p>}
        {text === null && !failed && <span className="spinner" aria-label="Loading" />}
        {text !== null && <pre className="reading-text">{text}</pre>}
        {cut && <p className="settings-footer">Showing the first 256 KB.</p>}
      </div>
    </>
  );
}
