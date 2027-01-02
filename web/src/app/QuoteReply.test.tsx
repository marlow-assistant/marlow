// Selecting words in a reply and answering just those
// (docs/tasks/quote-reply.md): the bar a selection brings up, the words
// staged above the composer, and the quote in the sent bubble.
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { Todo } from "../lib/apiModels";
import type { ChatStore } from "../lib/chatStore";
import type { ChatMessage } from "../lib/types";
import { Composer } from "./Composer";
import { Copyable } from "./CopyMenu";
import { MessageRow } from "./MessageRow";
import { SelectionBar } from "./SelectionBar";

beforeEach(() => vi.useRealTimers());
afterEach(() => {
  window.getSelection()?.removeAllRanges();
  cleanup();
});

const reply: ChatMessage = {
  id: "r1", role: "assistant", status: "done", createdAt: 1,
  text: "Take the **early** ferry.\n\nIt is quieter.",
};
const mine: ChatMessage = { id: "u1", role: "user", status: "done", createdAt: 0, text: "Which ferry?" };

function setup({ reader = null as never, touch = false } = {}) {
  const onReply = vi.fn();
  render(
    <>
      {[mine, reply].map((m) => (
        <MessageRow key={m.id} message={m} store={{} as ChatStore} isNew={false} onImageLoad={() => {}} />
      ))}
      <SelectionBar onReply={onReply} textOf={(id) => (id === "r1" ? reply.text : undefined)} reader={reader} />
    </>,
  );
  if (touch) fireEvent.pointerDown(screen.getByText("It is quieter."), { pointerType: "touch" });
  return onReply;
}

/** Selects from `a` in one node to `b` in another, as a drag would. */
function select(from: Node, a: number, to: Node, b: number) {
  act(() => {
    window.getSelection()!.setBaseAndExtent(from, a, to, b);
    document.dispatchEvent(new Event("selectionchange"));
  });
}
const words = (text: string) => screen.getByText(text).firstChild!;
const bar = () => screen.queryByTestId("selection-bar");

describe("the selection bar", () => {
  it("selecting part of a reply offers Quote, with just those words", () => {
    const onReply = setup();
    expect(bar()).toBeNull();
    select(words("It is quieter."), 3, words("It is quieter."), 13);
    fireEvent.click(screen.getByRole("button", { name: "Quote" }));
    expect(onReply).toHaveBeenCalledExactlyOnceWith("is quieter");
    expect(bar()).toBeNull();
    expect(window.getSelection()!.isCollapsed).toBe(true);
  });

  it("a selection made backwards, or across paragraphs, is the same words", () => {
    const onReply = setup();
    select(words("It is quieter."), 5, words("early"), 0);
    fireEvent.click(screen.getByRole("button", { name: "Quote" }));
    expect(onReply.mock.calls[0][0]).toMatch(/^early ferry\.\s*It is$/);
  });

  it("nothing for the user's own message, or one that runs out of the reply", () => {
    setup();
    select(words("Which ferry?"), 0, words("Which ferry?"), 5);
    expect(bar()).toBeNull();
    select(words("Which ferry?"), 0, words("It is quieter."), 5);
    expect(bar()).toBeNull();
  });

  it("a triple click ends at the start of what follows, and still counts", () => {
    const onReply = setup();
    const after = document.body.appendChild(document.createElement("p"));
    after.textContent = "after";
    select(words("It is quieter."), 0, after, 0);
    fireEvent.click(screen.getByRole("button", { name: "Quote" }));
    expect(onReply).toHaveBeenCalledWith("It is quieter.");
    after.remove();
  });

  it("goes when the selection does, but not while it is being pressed", () => {
    const onReply = setup();
    select(words("It is quieter."), 0, words("It is quieter."), 2);
    // iOS Safari drops the selection as the press starts, before the click.
    fireEvent.pointerDown(screen.getByRole("button", { name: "Quote" }));
    select(words("It is quieter."), 0, words("It is quieter."), 0);
    fireEvent.click(screen.getByRole("button", { name: "Quote" }));
    expect(onReply).toHaveBeenCalledWith("It");
    select(words("It is quieter."), 0, words("It is quieter."), 2);
    expect(bar()).not.toBeNull();
    select(words("It is quieter."), 0, words("It is quieter."), 0);
    expect(bar()).toBeNull();
  });

  it("on a touch screen it also has the whole-message actions; a mouse has right-click for those", () => {
    const reader = { reading: null, preparing: false, read: vi.fn(), stop: vi.fn(), subscribe: () => () => {} };
    setup({ reader: reader as never });
    select(words("It is quieter."), 0, words("It is quieter."), 2);
    expect(screen.queryByRole("button", { name: "Read all aloud" })).toBeNull();
    cleanup();
    setup({ reader: reader as never, touch: true });
    select(words("It is quieter."), 0, words("It is quieter."), 2);
    expect(screen.getByRole("button", { name: "Copy all" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Read all aloud" }));
    expect(reader.read).toHaveBeenCalledExactlyOnceWith("r1", reply.text);
  });
});

describe("holding a reply on a touch screen", () => {
  const touch = { pointerType: "touch", pointerId: 1, clientX: 100, clientY: 200 };

  it("is the system's text selection, not the Copy menu", () => {
    vi.useFakeTimers();
    setup();
    const target = screen.getByText("It is quieter.");
    fireEvent.pointerDown(target, touch);
    act(() => vi.advanceTimersByTime(1000));
    // Android's contextmenu event: left alone, so Chrome can select.
    expect(fireEvent.contextMenu(target, { clientX: 100, clientY: 200 })).toBe(true);
    expect(screen.queryByTestId("copy-menu")).toBeNull();
    vi.useRealTimers();
  });

  it("the mouse's right-click still opens it", () => {
    setup();
    const target = screen.getByText("It is quieter.");
    fireEvent.pointerDown(target, { ...touch, pointerType: "mouse" });
    fireEvent.contextMenu(target, { clientX: 100, clientY: 200 });
    expect(screen.getByTestId("copy-menu")).toBeTruthy();
  });

  it("a failed turn's reason keeps its menu", () => {
    vi.useFakeTimers();
    render(<Copyable text="Failed." className="x"><span>Failed.</span></Copyable>);
    fireEvent.pointerDown(screen.getByText("Failed."), touch);
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.getByTestId("copy-menu")).toBeTruthy();
    vi.useRealTimers();
  });
});

describe("the composer with words staged", () => {
  const WORDS = { text: "It is quieter." };
  function composer(send = vi.fn().mockResolvedValue(true), todo: Todo | null = null) {
    const onQuoted = vi.fn();
    const store = { send } as unknown as ChatStore;
    const ui = (quoted: typeof WORDS | null) => <Composer store={store} todo={todo} quoted={quoted} onQuoted={onQuoted} />;
    const view = render(ui(null));
    view.rerender(ui(WORDS));
    return { send, onQuoted };
  }
  const field = () => screen.getByRole("textbox", { name: "Message" });

  it("shows them, and is ready to type", () => {
    composer();
    expect(screen.getByTestId("staged-quote").textContent).toContain("It is quieter.");
    expect(document.activeElement).toBe(field());
  });

  it("sends them as the quote of what is typed, and clears", async () => {
    const { send, onQuoted } = composer();
    fireEvent.change(field(), { target: { value: "How much?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("How much?", [], WORDS, []));
    expect(onQuoted).toHaveBeenCalledWith(null);
  });

  it("the words alone are not a message", () => {
    composer();
    expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
  });

  it("puts them back if the send refuses", async () => {
    const { onQuoted } = composer(vi.fn().mockResolvedValue(false));
    fireEvent.change(field(), { target: { value: "How much?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(onQuoted.mock.calls).toEqual([[null], [WORDS]]));
  });

  it("a refused send leaves alone what was staged while it was going", async () => {
    let refuse = (_: boolean) => {};
    const send = vi.fn(() => new Promise<boolean>((done) => (refuse = done)));
    const store = { send } as unknown as ChatStore;
    const onQuoted = vi.fn();
    const onTodo = vi.fn();
    const todo = { id: "t1", title: "Book the ferry" } as Todo;
    const ui = (quoted: typeof WORDS | null, about: Todo | null) => (
      <Composer store={store} todo={about} onTodo={onTodo} quoted={quoted} onQuoted={onQuoted} />
    );
    const view = render(ui(WORDS, null));
    fireEvent.change(field(), { target: { value: "How much?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    view.rerender(ui(null, todo));
    await act(async () => refuse(false));
    expect(onQuoted.mock.calls).toEqual([[null]]);
    expect((field() as HTMLTextAreaElement).value).toBe("How much?");

    // And the other way round.
    onQuoted.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    view.rerender(ui({ text: "Newer." }, null));
    await act(async () => refuse(false));
    expect(onTodo.mock.calls).toEqual([[null]]);
    expect(onQuoted).not.toHaveBeenCalled();
  });

  it("the x takes them off", () => {
    const { onQuoted } = composer();
    fireEvent.click(screen.getByRole("button", { name: "Don't quote this" }));
    expect(onQuoted).toHaveBeenCalledWith(null);
  });
});

it("the sent bubble shows the words above the message", () => {
  render(<MessageRow message={{ ...mine, quote: { text: "It is quieter." } }} store={{} as ChatStore} isNew={false} onImageLoad={() => {}} />);
  expect(screen.getByTestId("user-quote").textContent).toBe("It is quieter.");
});
