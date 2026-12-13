// RND-4's long press on a touch screen. iOS Safari fires no `contextmenu` for
// a long press, and `.copyable` turns off its own callout, so on an iPhone a
// press and hold did nothing and Read aloud could not be reached (Mike's
// iPhone, 2026-12-13). A held touch opens the menu by itself.
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Copyable } from "./CopyMenu";

const bubble = () => screen.getByText("A reply").parentElement!;
const touch = { pointerType: "touch", pointerId: 1, clientX: 100, clientY: 200 };

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function open() {
  render(
    <Copyable text="A reply" className="bubble" readAloud={{ reading: false, onRead: vi.fn(), onStop: vi.fn() }}>
      <span>A reply</span>
    </Copyable>,
  );
}

describe("Copyable long press", () => {
  it("a held touch opens the menu with no contextmenu event", () => {
    open();
    fireEvent.pointerDown(bubble(), touch);
    act(() => vi.advanceTimersByTime(600));
    expect(screen.getByTestId("copy-menu")).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: "Read aloud" })).toBeTruthy();
  });

  it("a tap is not a long press", () => {
    open();
    fireEvent.pointerDown(bubble(), touch);
    act(() => vi.advanceTimersByTime(150));
    fireEvent.pointerUp(bubble(), touch);
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByTestId("copy-menu")).toBeNull();
  });

  it("a finger that moves is scrolling, not holding", () => {
    open();
    fireEvent.pointerDown(bubble(), touch);
    fireEvent.pointerMove(bubble(), { ...touch, clientY: 230 });
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByTestId("copy-menu")).toBeNull();
  });

  it("a scroll that takes the touch cancels it", () => {
    open();
    fireEvent.pointerDown(bubble(), touch);
    fireEvent.pointerCancel(bubble(), touch);
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByTestId("copy-menu")).toBeNull();
  });

  it("a mouse press and hold is not a long press: the mouse has right-click", () => {
    open();
    fireEvent.pointerDown(bubble(), { ...touch, pointerType: "mouse" });
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByTestId("copy-menu")).toBeNull();
  });

  it("Android's own contextmenu after the timer keeps the one menu", () => {
    open();
    fireEvent.pointerDown(bubble(), touch);
    act(() => vi.advanceTimersByTime(600));
    const ctx = fireEvent.contextMenu(bubble(), { clientX: 100, clientY: 200 });
    expect(ctx).toBe(false); // default prevented: no browser menu on top
    expect(screen.getAllByTestId("copy-menu")).toHaveLength(1);
  });
});
