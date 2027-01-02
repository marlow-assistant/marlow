import { memo, useContext, useState } from "react";
import type { ChatStore } from "../lib/chatStore";
import { segments } from "../lib/partialText";
import { fileKind, formatSize, truncateMiddle } from "../lib/fileInfo";
import { browserOpenDeps, inlineType, openAttachment } from "../lib/openAttachment";
import { attachmentIdsOf, imageKeysOf, type ChatMessage, type FileAttachment } from "../lib/types";
import { Markdown, SettledMarkdown } from "../markdown/Markdown";
import { Copyable } from "./CopyMenu";
import { FileIcon } from "./Icons";
import { useImageUrl, useStream } from "./hooks";
import { useReadAloud } from "./ReadAloud";
import { PhotoViewer } from "./PhotoViewer";
import { ReadingContext } from "./ReadingPane";

export interface RowProps {
  message: ChatMessage;
  store: ChatStore;
  divider?: string;
  /** SND-8: this user message's failed reply, when both are rendered. */
  failedReply?: ChatMessage;
  /** SND-8: this error placeholder is shown under its user bubble instead. */
  pairedAway?: boolean;
  isNew: boolean;
  /** Set on the last row only, while a turn is in flight. Inside the row, so
   * the follow-scroll keeps it in view with the reply. */
  working?: string;
  onImageLoad: () => void;
}

/** One transcript row. The divider is part of the row (SCR-13: measure the
 * thing you scroll to), and the row element carries `data-id` so the
 * follow-scroll can find it. Memoised: a list re-render only re-renders rows
 * whose message changed. */
export const MessageRow = memo(function MessageRow(props: RowProps) {
  const { message } = props;
  return (
    <div
      className={`row row-${message.role}${props.isNew ? " row-new" : ""}`}
      data-id={message.id}
      data-role={message.role}
      data-status={message.status}
    >
      {props.divider && (
        <div className="divider" role="separator">
          {props.divider}
        </div>
      )}
      {message.role === "user" ? <UserBubble {...props} /> : <AssistantRow {...props} />}
      {props.working !== undefined && <WorkingStatus label={props.working} />}
    </div>
  );
});

/** One photo, or the grey square it will be. `tile` fills a grid cell. A
 * loaded photo opens full screen when tapped; the grey square has nothing to
 * open. The img itself is the control, not a wrapping button, so the bubble's
 * `:last-child` margins and the grid cells stay as they were. */
function BubbleImage({
  store,
  imageKey,
  onImageLoad,
  onOpen,
  tile = false,
}: {
  store: ChatStore;
  imageKey: string | undefined;
  onImageLoad: () => void;
  onOpen: () => void;
  tile?: boolean;
}) {
  const url = useImageUrl(store, imageKey);
  const cls = tile ? "bubble-tile" : "bubble-image";
  return url ? (
    <img
      className={`${cls} bubble-photo`}
      src={url}
      alt="Attached photo"
      role="button"
      tabIndex={0}
      aria-label="Open photo"
      onLoad={onImageLoad}
      onClick={onOpen}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onOpen();
        }
      }}
    />
  ) : (
    <div className={`${cls} placeholder-image`} aria-label="Photo loading" />
  );
}

/** A file in a bubble: its icon, name and size. Tapping it fetches the file
 * (not before: it can be large and the bubble doesn't need it) and opens or
 * saves it by the fixed rule in lib/openAttachment.ts. Until the server has
 * the row there is no id to fetch with, so the chip waits. */
function FileChip({ file, store }: { file: FileAttachment; store: ChatStore }) {
  const name = file.name ?? "File";
  const size = formatSize(file.size);
  const { id } = file;
  const openBeside = useContext(ReadingContext);
  return (
    <button
      type="button"
      className="bubble-file"
      data-testid="bubble-file"
      title={name}
      disabled={!id}
      onClick={() => {
        if (!id) return;
        if (openBeside && inlineType(file.mime)?.startsWith("text/")) {
          openBeside({ kind: "text", file: { id, mime: file.mime, name: file.name } });
          return;
        }
        void openAttachment(
          { id, mime: file.mime, name: file.name },
          browserOpenDeps((attachmentId) => store.fetchFile(attachmentId), (m) => store.showNotice(m)),
        );
      }}
    >
      <FileIcon kind={fileKind(name)} size={28} />
      <span className="bubble-file-text">
        <span className="bubble-file-name">{truncateMiddle(name, BUBBLE_NAME_CHARS)}</span>
        {size && <span className="bubble-file-size">{size}</span>}
      </span>
    </button>
  );
}

/** Characters of a file's name shown in its chip row. */
const BUBBLE_NAME_CHARS = 28;

function UserBubble({ message, store, failedReply, onImageLoad }: RowProps) {
  // A server row's slots follow its attachment ids (so a bubble shows a
  // placeholder per photo still arriving); this client's own send has keys only.
  const ids = attachmentIdsOf(message);
  const keys = ids.length > 0 ? ids.map((id) => `att:${id}`) : imageKeysOf(message);
  const have = imageKeysOf(message);
  // The photos the viewer steps through: the loaded ones, in bubble order.
  const loaded = keys.filter((key) => have.includes(key));
  const [viewing, setViewing] = useState<string | null>(null);
  const openBeside = useContext(ReadingContext);
  const open = (key: string) => () => (openBeside ? openBeside({ kind: "photos", keys: loaded, start: key }) : setViewing(key));
  return (
    <>
      <div className="user-line">
        {failedReply && (
          <button
            type="button"
            className="retry-arrow"
            aria-label="Retry"
            title="Retry"
            onClick={() => store.retry(failedReply.id)}
          >
            ↻
          </button>
        )}
        <div className="bubble bubble-user">
          {keys.length === 1 && (
            <BubbleImage
              store={store}
              imageKey={have.includes(keys[0]) ? keys[0] : undefined}
              onImageLoad={onImageLoad}
              onOpen={open(keys[0])}
            />
          )}
          {keys.length > 1 && (
            <div className={`bubble-grid bubble-grid-${keys.length}`} data-testid="bubble-grid">
              {keys.map((key) => (
                <BubbleImage
                  key={key}
                  store={store}
                  imageKey={have.includes(key) ? key : undefined}
                  onImageLoad={onImageLoad}
                  onOpen={open(key)}
                  tile
                />
              ))}
            </div>
          )}
          {message.files?.map((file, i) => (
            <FileChip key={file.id ?? i} file={file} store={store} />
          ))}
          {message.quote && (
            <blockquote className="user-quote" data-testid="user-quote">
              {"text" in message.quote ? (
                <span className="user-quote-title">{message.quote.text}</span>
              ) : (
                <>
                  <span className="user-quote-emoji" aria-hidden="true">
                    {message.quote.emoji}
                  </span>
                  <span className="user-quote-title">{message.quote.title}</span>
                </>
              )}
            </blockquote>
          )}
          {message.text && <div className="user-text">{message.text}</div>}
        </div>
      </div>
      {failedReply && <ErrorCaption text={failedReply.text} className="failed-caption" />}
      {viewing !== null && loaded.length > 0 && (
        <PhotoViewer
          store={store}
          keys={loaded}
          start={viewing}
          onClose={() => setViewing(null)}
        />
      )}
    </>
  );
}

function AssistantRow({ message, store, pairedAway }: RowProps) {
  switch (message.status) {
    case "done":
      // STR-8: a tools-only turn gets no bubble, not an empty pill.
      if (!message.text.trim()) return null;
      return <DoneReply message={message} />;
    case "error":
      if (pairedAway) return null;
      return (
        <div className="assistant-error">
          <ErrorCaption text={message.text} className="inline-error" />
          {message.clientMsgId && (
            <button type="button" className="link-button" onClick={() => store.retry(message.id)}>
              Retry
            </button>
          )}
        </div>
      );
    case "stalled":
      return <div className="status-line">{message.text}</div>;
    default:
      return <InFlight message={message} store={store} />;
  }
}

/** A finished reply. Its words can be selected to answer just those
 * (`SelectionBar`), by a drag or a touch-and-hold; a right-click has Copy, Read
 * aloud and, with room, Open beside chat. */
function DoneReply({ message }: { message: ChatMessage }) {
  const readAloud = useReadAloud(message.id, message.text);
  const openBeside = useContext(ReadingContext);
  return (
    <div className="assistant-line" data-quotable={message.id}>
      <Copyable selectable text={message.text} className="bubble bubble-assistant" readAloud={readAloud} onBeside={openBeside ? () => openBeside({ kind: "reply", id: message.id, text: message.text }) : undefined}>
        <SettledMarkdown text={message.text} />
      </Copyable>
    </div>
  );
}

/** The placeholder while a turn is in flight: the reply so far, nothing until
 * there is some. The only part of the list that re-renders per typewriter tick
 * (STR-12): it subscribes to its own stream, and its markdown is parsed
 * uncached. What the turn is doing is not said here (`WorkingStatus`). */
function InFlight({ message, store }: { message: ChatMessage; store: ChatStore }) {
  const stream = useStream(store, message.id);
  const text = stream?.text ?? "";
  const pieces = text ? segments(text, stream?.marks ?? []) : [];
  return (
    <>
      {pieces.map((piece, i) => (
        // STR-4: each piece between tool calls is its own block.
        <div className="assistant-line" key={i}>
          <div className="bubble bubble-assistant">
            <Markdown text={piece} />
          </div>
        </div>
      ))}
    </>
  );
}

/** What Marlow is doing, at the foot of the conversation (STA-1). One for the
 * whole chat, not one per reply: with a second message sent mid-turn, each
 * placeholder drew its own, and the older one's tool label came and went above
 * the second message while the newer one sat below it (Mike, 2026-12-22). */
function WorkingStatus({ label }: { label: string }) {
  return (
    <div className="working" aria-live="polite">
      <span className="working-dots" aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      <span className="working-label">{label}</span>
    </div>
  );
}

function ErrorCaption({ text, className }: { text: string; className: string }) {
  // RND-4: the error text is copyable (press and hold); it is what gets pasted
  // into a debugging session.
  return (
    <Copyable text={text} className={className}>
      <span className="error-text">{text}</span>
    </Copyable>
  );
}
