// Words selected in one of Marlow's replies, and what to do with them
// (docs/tasks/quote-reply.md). iOS puts Reply in the system's own selection
// popup (`ReplyTextView.swift`); a web page can't, so this is a bar of ours
// beside it: near the words for a mouse, over the composer on a touch screen,
// where the browser's own popup and the selection handles are in the way.
import { useContext, useEffect, useRef, useState } from "react";
import type { Reader } from "./ReadAloud";
import { ReadingContext } from "./ReadingPane";

/** Marks what can be quoted: a finished reply, holding its message id. */
export const QUOTABLE = "data-quotable";

export interface SelectionBarProps {
  onReply: (words: string) => void;
  /** The whole message's source text, for Copy all and Read all aloud. */
  textOf: (id: string) => string | undefined;
  reader: Reader | null;
}

interface Selected {
  id: string;
  words: string;
  touch: boolean;
  /** Where the words end on screen; unused on a touch screen. */
  x: number;
  y: number;
}

/** The selection, if it is words inside one reply. */
function selectedWords(): { id: string; words: string; range: Range } | null {
  const sel = window.getSelection();
  if (!sel || sel.isCollapsed || sel.rangeCount === 0) return null;
  const words = sel.toString().trim();
  if (!words) return null;
  const range = sel.getRangeAt(0);
  const node = range.startContainer;
  const reply = (node instanceof Element ? node : node.parentElement)?.closest(`[${QUOTABLE}]`);
  if (!reply) return null;
  if (!reply.contains(range.endContainer)) {
    // A triple click on the last paragraph ends at the start of whatever
    // comes next, having selected none of it. Anything more is two messages.
    const past = range.cloneRange();
    past.setStartAfter(reply);
    if (past.toString().trim()) return null;
  }
  return { id: reply.getAttribute(QUOTABLE)!, words, range };
}

/** Whether `rect` is out of sight in what scrolls it. */
function scrolledAway(node: Node, rect: DOMRect): boolean {
  for (let el = node.parentElement; el; el = el.parentElement) {
    if (!/auto|scroll/.test(getComputedStyle(el).overflowY)) continue;
    const view = el.getBoundingClientRect();
    return rect.bottom <= view.top || rect.top >= view.bottom;
  }
  return false;
}

const PRESS_MS = 400;
const MARGIN = 8;
const GAP = 8;
const HEIGHT = 40;
const WIDTH = 88;

export function SelectionBar({ onReply, textOf, reader }: SelectionBarProps) {
  const [selected, setSelected] = useState<Selected | null>(null);
  const openBeside = useContext(ReadingContext);
  const ref = useRef<HTMLDivElement>(null);
  const pressing = useRef(false);

  useEffect(() => {
    let touch = false;
    let dragging = false;
    let settle: ReturnType<typeof setTimeout> | undefined;
    const update = () => {
      // iOS Safari drops the selection as a press on the bar starts, before
      // the click: the bar keeps what it had until the press is over.
      if (pressing.current || dragging) return;
      const now = selectedWords();
      if (!now) {
        setSelected(null);
        return;
      }
      // jsdom has no layout, so no rects.
      const rects = now.range.getClientRects?.() ?? [];
      const last = rects[rects.length - 1];
      // The docked bar isn't at the words, so it can stay.
      if (last && !touch && scrolledAway(now.range.endContainer, last)) {
        setSelected(null);
        return;
      }
      setSelected({ id: now.id, words: now.words, touch, x: last?.right ?? 0, y: last?.bottom ?? 0 });
    };
    const down = (e: PointerEvent) => {
      clearTimeout(settle);
      pressing.current = !!ref.current?.contains(e.target as Node);
      if (pressing.current) return;
      touch = e.pointerType === "touch";
      // With a mouse the bar waits for the end of the drag.
      dragging = e.pointerType === "mouse" && e.button === 0;
    };
    const up = () => {
      if (!pressing.current && !dragging) return;
      dragging = false;
      // A press on the bar ends in a click, which a phone may send a moment
      // later, and which ends the press itself (`finish`). This is for one
      // that slid off and never clicked.
      settle = setTimeout(
        () => {
          pressing.current = false;
          update();
        },
        pressing.current ? PRESS_MS : 0,
      );
    };
    document.addEventListener("selectionchange", update);
    document.addEventListener("pointerdown", down, true);
    document.addEventListener("pointerup", up, true);
    document.addEventListener("pointercancel", up, true);
    // Capture: the transcript's own scroll does not bubble to document.
    document.addEventListener("scroll", update, true);
    return () => {
      clearTimeout(settle);
      document.removeEventListener("selectionchange", update);
      document.removeEventListener("pointerdown", down, true);
      document.removeEventListener("pointerup", up, true);
      document.removeEventListener("pointercancel", up, true);
      document.removeEventListener("scroll", update, true);
    };
  }, []);

  if (!selected) return null;
  const { id, words, touch } = selected;
  const all = textOf(id);
  const finish = (act: () => void) => () => {
    pressing.current = false;
    window.getSelection()?.removeAllRanges();
    setSelected(null);
    act();
  };
  const near = {
    left: Math.max(MARGIN, Math.min(selected.x - WIDTH / 2, window.innerWidth - WIDTH - MARGIN)),
    top: Math.max(MARGIN, Math.min(selected.y + GAP, window.innerHeight - HEIGHT - MARGIN)),
  };
  return (
    <div
      ref={ref}
      className={`selection-bar ${touch ? "selection-bar-docked" : "selection-bar-near"}`}
      style={touch ? undefined : near}
      role="toolbar"
      aria-label="Selected text"
      data-testid="selection-bar"
      // A press must not take the selection with it.
      onMouseDown={(e) => e.preventDefault()}
    >
      <button type="button" className="selection-reply" onClick={finish(() => onReply(words))}>
        Reply
      </button>
      {/* Right-click has these for a mouse; on a touch screen holding a reply
          selects, so there is no other way to them. */}
      {touch && all !== undefined && (
        <>
          <button type="button" onClick={finish(() => void navigator.clipboard?.writeText(all).catch(() => {}))}>
            Copy all
          </button>
          {reader && (
            <button type="button" onClick={finish(() => reader.read(id, all))}>
              Read all aloud
            </button>
          )}
          {openBeside && (
            <button type="button" onClick={finish(() => openBeside({ kind: "reply", id, text: all }))}>
              Open beside
            </button>
          )}
        </>
      )}
    </div>
  );
}
