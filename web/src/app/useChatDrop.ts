import { useEffect, useRef, useState } from "react";

/** Files, links and text dragged onto the chat from another app or tab
 * (docs/tasks/ipad.md, part 3). Returns whether something is held over it.
 *
 * On the window, not the chat's own element: left alone, the browser opens a
 * file dropped anywhere on the page in this tab, and the chat is gone. */
export function useChatDrop(blocked: boolean, onFiles: (files: File[]) => void, onText: (text: string) => void): boolean {
  const [over, setOver] = useState(false);
  const latest = useRef({ blocked, onFiles, onText });
  latest.current = { blocked, onFiles, onText };

  useEffect(() => {
    // Our own text or a photo from the conversation, dragged within the page.
    let ours = false;
    const hasFiles = (e: DragEvent) => !!e.dataTransfer?.types.includes("Files");
    /** The browser's to handle: nothing we take, or words over the message
     * field, which puts them at the cursor itself. */
    const notOurs = (e: DragEvent) =>
      ours ||
      (!hasFiles(e) && (!e.dataTransfer?.types.includes("text/plain") || (e.target as Element).closest?.("textarea, input")));
    // A panel, a card or voice mode is the chat's sibling in the deck.
    const onChat = (e: DragEvent) => {
      const layer = (e.target as Element).closest?.(".deck > *");
      return !latest.current.blocked && (!layer || layer.matches(".chat"));
    };

    const onStart = () => {
      ours = true;
    };
    const onEnd = () => {
      ours = false;
    };
    const onOver = (e: DragEvent) => {
      if (notOurs(e)) return setOver(false);
      e.preventDefault();
      const takes = onChat(e);
      if (e.dataTransfer) e.dataTransfer.dropEffect = takes ? "copy" : "none";
      setOver(takes);
    };
    const onLeave = (e: DragEvent) => {
      if (!e.relatedTarget) setOver(false);
    };
    const onDrop = (e: DragEvent) => {
      setOver(false);
      if (notOurs(e)) return;
      e.preventDefault();
      if (!onChat(e)) return;
      const files = Array.from(e.dataTransfer?.files ?? []);
      if (files.length > 0) latest.current.onFiles(files);
      else latest.current.onText(e.dataTransfer?.getData("text/plain") ?? "");
    };

    window.addEventListener("dragstart", onStart);
    window.addEventListener("dragend", onEnd);
    window.addEventListener("dragenter", onOver);
    window.addEventListener("dragover", onOver);
    window.addEventListener("dragleave", onLeave);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("dragstart", onStart);
      window.removeEventListener("dragend", onEnd);
      window.removeEventListener("dragenter", onOver);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("dragleave", onLeave);
      window.removeEventListener("drop", onDrop);
    };
  }, []);

  return over;
}
