import { useEffect, useRef, useState, type MouseEvent, type PointerEvent, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";

/** RND-4: whole-message Copy, the way iOS offers it: press and hold the bubble
 * (or right-click it, or the context-menu key on it) for a one-item menu.
 * Replaced a "Copy" link beside every reply (Mike, 2026-10-02, on the Android
 * emulator). Android Chrome and Firefox both surface a long press as a
 * `contextmenu` event, so one handler covers touch, mouse and keyboard.
 * iOS Safari fires none for a long press, and `.copyable` turns off its own
 * callout, so on an iPhone a press and hold did nothing and Read aloud could
 * not be reached (Mike's iPhone, 2026-12-13). A touch held still for
 * LONG_PRESS_MS opens the menu itself; Android's contextmenu, arriving after,
 * finds it open and keeps the one menu.
 *
 * A reader who has selected part of the text gets the browser's own menu
 * instead, so copying a sentence still works on desktop.
 *
 * `selectable` (docs/tasks/quote-reply.md, Mike, 2027-01-02): holding a finished
 * reply on a touch screen selects its text instead, as in other chat apps, and
 * `SelectionBar` has the whole-message actions. The menu is then the mouse's
 * and the keyboard's. */
export function Copyable({
  text,
  className,
  children,
  readAloud,
  onBeside,
  selectable = false,
}: {
  text: string;
  className: string;
  selectable?: boolean;
  children: ReactNode;
  /** A finished reply's "Read aloud" (docs/tasks/read-aloud.md), under Copy. */
  readAloud?: ReadAloudItem;
  /** Opens the reply beside the chat, where there is room for that. */
  onBeside?: () => void;
}) {
  const [at, setAt] = useState<{ x: number; y: number } | null>(null);
  const open = useRef(false);
  open.current = at !== null;
  const touched = useRef(false);
  const press = useRef<{ timer: ReturnType<typeof setTimeout>; x: number; y: number } | null>(null);
  const endPress = () => {
    if (press.current) clearTimeout(press.current.timer);
    press.current = null;
  };
  useEffect(() => endPress, []);
  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    endPress();
    touched.current = e.pointerType === "touch";
    if (!touched.current || selectable) return;
    const x = e.clientX;
    const y = e.clientY;
    press.current = {
      x,
      y,
      timer: setTimeout(() => {
        press.current = null;
        if (!open.current) setAt({ x, y });
      }, LONG_PRESS_MS),
    };
  };
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const p = press.current;
    if (p && Math.hypot(e.clientX - p.x, e.clientY - p.y) > LONG_PRESS_SLOP) endPress();
  };
  const onContextMenu = (e: MouseEvent<HTMLDivElement>) => {
    // Android's long press. Preventing it would stop the selection.
    if (selectable && touched.current) return;
    if (at) {
      e.preventDefault();
      return;
    }
    const sel = window.getSelection();
    if (sel && !sel.isCollapsed && sel.anchorNode && e.currentTarget.contains(sel.anchorNode)) return;
    e.preventDefault();
    let x = e.clientX;
    let y = e.clientY;
    if (x === 0 && y === 0) {
      // The context-menu key: no pointer, so anchor to the bubble.
      const r = e.currentTarget.getBoundingClientRect();
      x = r.left + 16;
      y = r.top + 16;
    }
    setAt({ x, y });
  };
  return (
    <div
      className={`${className} copyable${selectable ? " copyable-selectable" : ""}`}
      tabIndex={0}
      onContextMenu={onContextMenu}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={endPress}
      onPointerCancel={endPress}
    >
      {children}
      {at && <CopyMenu text={text} at={at} readAloud={readAloud} onBeside={onBeside} onClose={() => setAt(null)} />}
    </div>
  );
}

/** About iOS's own long-press delay. */
const LONG_PRESS_MS = 500;
/** How far a finger may drift and still be holding, not scrolling. */
const LONG_PRESS_SLOP = 10;

export interface ReadAloudItem {
  /** This message is the one being read: the item stops it instead. */
  reading: boolean;
  onRead: () => void;
  onStop: () => void;
}

const MENU_WIDTH = 132;
const WIDE_MENU_WIDTH = 164;
/** One item's height, and the menu's padding round them. */
const ITEM_HEIGHT = 36;
const MENU_PADDING = 8;
const MARGIN = 8;

/** How a small menu goes away: a press outside `ref` or Escape, and, for a
 * menu placed at fixed coordinates, a scroll or a resize that would leave it
 * floating where the thing it belonged to used to be. Focuses the first menu
 * item on open (not the first button: the photo menu watches a wrapper that
 * also holds "+"). Shared by the Copy menu and the composer's photo menu.
 *
 * `anchored`: the menu is positioned in CSS against its control, so it moves
 * with it. It must not close on resize or scroll: with
 * `interactive-widget=resizes-content`, opening the photo menu while the soft
 * keyboard is up moves focus off the textarea, the keyboard closes, and the
 * page resizes and scrolls under the menu that just opened. */
export function useMenuDismiss(
  ref: RefObject<HTMLElement | null>,
  onClose: () => void,
  { anchored = false }: { anchored?: boolean } = {},
) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    ref.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus({ preventScroll: true });
    const away = (e: Event) => {
      if (!ref.current?.contains(e.target as Node)) close.current();
    };
    const dismiss = () => close.current();
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
    };
    document.addEventListener("pointerdown", away, true);
    if (!anchored) {
      // Capture: the transcript scroller's scroll does not bubble to document.
      document.addEventListener("scroll", dismiss, true);
      window.addEventListener("resize", dismiss);
    }
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", away, true);
      document.removeEventListener("scroll", dismiss, true);
      window.removeEventListener("resize", dismiss);
      document.removeEventListener("keydown", key);
    };
  }, [ref, anchored]);
}

function CopyMenu({
  text,
  at,
  readAloud,
  onBeside,
  onClose,
}: {
  text: string;
  at: { x: number; y: number };
  readAloud?: ReadAloudItem;
  onBeside?: () => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  const [copied, setCopied] = useState(false);
  useMenuDismiss(ref, onClose);

  const menuHeight = (1 + (readAloud ? 1 : 0) + (onBeside ? 1 : 0)) * ITEM_HEIGHT + MENU_PADDING;
  // Above the finger, so the hand does not cover it; below if there is no room.
  const width = onBeside ? WIDE_MENU_WIDTH : MENU_WIDTH;
  const left = Math.max(MARGIN, Math.min(at.x - width / 2, window.innerWidth - width - MARGIN));
  const above = at.y - menuHeight - 24;
  const top = above >= MARGIN ? above : Math.min(at.y + 24, window.innerHeight - menuHeight - MARGIN);

  return createPortal(
    <div className="copy-menu" role="menu" ref={ref} style={{ left, top, minWidth: width }} data-testid="copy-menu">
      <button
        type="button"
        role="menuitem"
        disabled={copied}
        onClick={() => {
          void navigator.clipboard
            ?.writeText(text)
            .then(() => {
              setCopied(true);
              setTimeout(() => close.current(), 700);
            })
            .catch(() => close.current());
        }}
      >
        {copied ? "Copied" : "Copy"}
      </button>
      {readAloud && (
        <button
          type="button"
          role="menuitem"
          onClick={() => {
            if (readAloud.reading) readAloud.onStop();
            else readAloud.onRead();
            close.current();
          }}
        >
          {readAloud.reading ? "Stop reading" : "Read aloud"}
        </button>
      )}
      {onBeside && (
        <button
          type="button"
          role="menuitem"
          onClick={() => {
            onBeside();
            close.current();
          }}
        >
          Open beside chat
        </button>
      )}
    </div>,
    document.body,
  );
}
