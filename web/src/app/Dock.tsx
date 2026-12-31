// Ideas, To-dos, the Marlow panel and Settings beside the chat in a wide window
// (docs/tasks/ipad.md), over it in a narrow one. iOS: `PanelPlacement`.
import { createContext, useContext, useSyncExternalStore, type ReactNode } from "react";

export type PanelName = "ideas" | "todos" | "marlow" | "settings";

/** iOS's widths: 520 of chat beside a 380 panel. The height keeps a phone on
 * its side out: wide enough, but too short for a list. It is the screen's, not
 * the window's, which an Android tablet's keyboard shrinks: the panel would
 * become a sheet over the field being typed in. */
export const DOCK_QUERY = "(min-width: 900px) and (min-device-height: 500px)";

/** Each on its own button's side; Marlow's is in the middle, and opens on the
 * right (Mike, 2026-12-30). */
export function sideOf(panel: PanelName | "reading"): "left" | "right" {
  return panel === "ideas" || panel === "todos" ? "left" : "right";
}

function subscribe(fn: () => void): () => void {
  if (typeof matchMedia !== "function") return () => {};
  const query = matchMedia(DOCK_QUERY);
  query.addEventListener("change", fn);
  return () => query.removeEventListener("change", fn);
}

export const docksNow = () => typeof matchMedia === "function" && matchMedia(DOCK_QUERY).matches;

export function useDocks(): boolean {
  return useSyncExternalStore(subscribe, docksNow);
}

/** Whether the panels are beside the chat. */
export const DockContext = createContext(false);

/** A panel's outer box. Beside the chat it is not a dialog: the chat still
 * works. The element is the same either way, so a resize keeps what is open
 * inside it. */
export function Sheet({ panel, label, children }: { panel: PanelName | "reading"; label: string; children: ReactNode }) {
  const docked = useContext(DockContext);
  return (
    <div
      className={panel === "reading" ? "sheet sheet-reading" : "sheet"}
      role={docked ? "complementary" : "dialog"}
      aria-label={label}
      data-dock={docked ? sideOf(panel) : undefined}
    >
      {children}
    </div>
  );
}

/** Done on a sheet, an × beside the chat. */
export function SheetClose({ onClose }: { onClose: () => void }) {
  return useContext(DockContext) ? (
    <button type="button" className="sheet-x" aria-label="Close" onClick={onClose}>
      ✕
    </button>
  ) : (
    <button type="button" onClick={onClose}>
      Done
    </button>
  );
}
