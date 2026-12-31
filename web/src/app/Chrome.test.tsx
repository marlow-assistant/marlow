// The chat's chrome (iOS parity): the presence header, Settings, and how Chat
// wires the gear and the avatar to their sheets.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import type { Api } from "../lib/api";
import type { ChatState, ChatStore } from "../lib/chatStore";
import { DEFAULT_FACE, FACES } from "../lib/faces";
import { LocationWatcher } from "../lib/location";
import type { ChatMessage } from "../lib/types";
import type { ChangeEntry } from "../lib/whatsNew";
import { Chat } from "./Chat";
import { DOCK_QUERY } from "./Dock";
import { PresenceHeader } from "./Header";
import { Settings, type SettingsProps } from "./Settings";

afterEach(cleanup);

function header(over: Partial<Parameters<typeof PresenceHeader>[0]> = {}) {
  const props = {
    busy: false,
    face: DEFAULT_FACE,
    ideasDot: false,
    todosBadge: 0,
    onSettings: vi.fn(),
    onAvatar: vi.fn(),
    onIdeas: vi.fn(),
    onTodos: vi.fn(),
    ...over,
  };
  return { ...render(<PresenceHeader {...props} />), props };
}

describe("presence header", () => {
  it("shows Marlow in the pill when idle, with no ring", () => {
    header();
    expect(screen.getByTestId("presence").textContent).toBe("Marlow");
    expect(screen.queryByTestId("avatar-ring")).toBeNull();
  });

  it("shows the chosen face in its header crop, zoomed toward that face's own anchor", () => {
    const { container } = header({ face: FACES[6] });
    const img = container.querySelector(".avatar-face img") as HTMLImageElement;
    expect(img.getAttribute("src")).toBe("/faces/marlow-7.jpg");
    expect(img.style.transformOrigin).toBe("65% 5%");
    expect(img.style.transform).toBe(`scale(${FACES[6].header.zoom})`);
  });

  it("rings while working, and the pill still says Marlow: the words are at the foot of the chat", () => {
    header({ busy: true });
    expect(screen.getByTestId("presence").textContent).toBe("Marlow");
    expect(screen.getByTestId("avatar-ring")).toBeTruthy();
  });

  it("has no model chip and no menu or select: model and effort live in Settings", () => {
    header();
    expect(screen.queryByTestId("model-chip")).toBeNull();
    expect(document.querySelector("select")).toBeNull();
    expect(screen.queryByRole("button", { name: "Menu" })).toBeNull();
  });

  it("the avatar and the gear are labelled buttons that call back", () => {
    const { props } = header();
    fireEvent.click(screen.getByRole("button", { name: "Recent activity" }));
    expect(props.onAvatar).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(props.onSettings).toHaveBeenCalledTimes(1);
  });

  it("the lightbulb sits before the avatar and the gear, calls back, and shows its dot only when told to", () => {
    const { props, rerender } = header();
    expect(screen.queryByTestId("ideas-dot")).toBeNull();
    const bulb = screen.getByRole("button", { name: "Ideas" });
    const order = [bulb, screen.getByRole("button", { name: "Recent activity" }), screen.getByRole("button", { name: "Settings" })];
    // Document order is the visual order here: bulb, avatar column, gear.
    expect(order[0].compareDocumentPosition(order[2]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    fireEvent.click(bulb);
    expect(props.onIdeas).toHaveBeenCalledTimes(1);
    rerender(<PresenceHeader {...props} ideasDot />);
    expect(screen.getByTestId("ideas-dot")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Ideas" })).toBeTruthy();
  });
});

describe("the to-dos icon", () => {
  it("sits beside the lightbulb, on the gear's far side, and calls back", () => {
    const { props } = header();
    const todos = screen.getByRole("button", { name: "To-dos" });
    const bulb = screen.getByRole("button", { name: "Ideas" });
    expect(bulb.compareDocumentPosition(todos) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(todos.compareDocumentPosition(screen.getByRole("button", { name: "Settings" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(todos.parentElement).toBe(bulb.parentElement);
    fireEvent.click(todos);
    expect(props.onTodos).toHaveBeenCalledTimes(1);
  });

  it("shows the count only above zero, and says it to a screen reader once", () => {
    const { props, rerender } = header();
    expect(screen.queryByTestId("todos-badge")).toBeNull();
    rerender(<PresenceHeader {...props} todosBadge={3} />);
    expect(screen.getByTestId("todos-badge").textContent).toBe("3");
    expect(screen.getByTestId("todos-badge").getAttribute("aria-hidden")).toBe("true");
    expect(screen.getByRole("button", { name: "To-dos, 3 need attention" })).toBeTruthy();
    rerender(<PresenceHeader {...props} todosBadge={120} />);
    expect(screen.getByTestId("todos-badge").textContent).toBe("99+");
  });
});

function stubStore(over: Partial<ChatState> = {}) {
  const state: ChatState = {
    messages: [],
    hasOlderOnServer: false,
    awaitingFirstFetch: false,
    loadingEarlier: false,
    reauthNeeded: false,
    reauthPrewarn: false,
    queuePaused: false,
    serverModel: null,
    serverBuild: null,
    connection: "idle",
    pendingPermission: null,
    usageReport: null,
    notice: null,
    effort: "low",
    ...over,
  };
  return {
    subscribe: () => () => {},
    getState: () => state,
    getStream: () => undefined,
    subscribeStream: () => () => {},
    onFeedback: () => () => {},
    setEffort: vi.fn(),
    send: vi.fn(),
  } as unknown as ChatStore & { setEffort: ReturnType<typeof vi.fn> };
}

/** No update card in these tests (WhatsNew.test.tsx covers it). */
const NO_CHANGES: ChangeEntry[] = [];

const api = {
  activity: vi.fn().mockResolvedValue({ entries: [], next_before: null }),
  identity: vi.fn().mockResolvedValue({ files: [], schedules: {} }),
  identityFile: vi.fn(),
  webPushKey: vi.fn(),
  registerWebPush: vi.fn(),
} as unknown as Api;

describe("panels in a wide window", () => {
  let wide = true;
  let changed: (() => void)[] = [];
  const setWide = (now: boolean) => {
    wide = now;
    act(() => changed.forEach((fn) => fn()));
  };
  beforeEach(() => {
    wide = true;
    changed = [];
    vi.stubGlobal("matchMedia", (media: string) => ({
      media,
      matches: media === DOCK_QUERY && wide,
      addEventListener: (_: string, fn: () => void) => changed.push(fn),
      removeEventListener: (_: string, fn: () => void) => (changed = changed.filter((c) => c !== fn)),
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  const todo = { id: "t1", title: "Water the plants", notes: null, due: null, state: "open", source: "user", created: "2026-11-01T08:00:00-05:00", closed: null, snoozed_until: null };
  const wideApi = { ...api, todos: vi.fn().mockResolvedValue([todo]), ideas: vi.fn().mockResolvedValue([]) } as unknown as Api;
  const chat = (over: Partial<ChatState> = {}) => {
    const location = new LocationWatcher({ sharing: "off", geolocation: undefined, isVisible: () => true });
    return render(<Chat store={stubStore(over)} location={location} api={wideApi} token="abcdef123456" face={DEFAULT_FACE} onFace={() => {}} onEffort={() => {}} onUnpair={() => {}} bundledChanges={NO_CHANGES} />);
  };
  const button = (name: string) => screen.getByRole("button", { name });
  const side = (name: string) => screen.getByRole("complementary", { name }).closest("[data-dock]")?.getAttribute("data-dock");

  it("each opens beside the chat, on its own button's side, one at a time", () => {
    chat();
    fireEvent.click(button("Ideas"));
    expect(side("Ideas")).toBe("left");
    fireEvent.click(button("To-dos"));
    expect(side("To-dos")).toBe("left");
    expect(screen.queryByRole("complementary", { name: "Ideas" })).toBeNull();
    fireEvent.click(button("Recent activity"));
    expect(side("Marlow")).toBe("right");
    fireEvent.click(button("Settings"));
    expect(side("Settings")).toBe("right");
    // Not a dialog: the chat beside it still works.
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("its own button closes it, and so does Close", () => {
    chat();
    fireEvent.click(button("To-dos"));
    fireEvent.click(button("To-dos"));
    expect(screen.queryByRole("complementary")).toBeNull();
    fireEvent.click(button("Settings"));
    fireEvent.click(button("Close"));
    expect(screen.queryByRole("complementary")).toBeNull();
  });

  it("Talk about it stages the to-do and leaves the list open", async () => {
    chat();
    fireEvent.click(button("To-dos"));
    fireEvent.click(await screen.findByRole("button", { name: "More for Water the plants" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Talk about it" }));
    expect(screen.getByText("Talking about")).toBeTruthy();
    expect(screen.getByRole("complementary", { name: "To-dos" })).toBeTruthy();
  });

  it("fetches the open list again when a reply ends, in an error too", async () => {
    const at = (status: ChatMessage["status"]) => [{ id: "a1", role: "assistant", status, text: "x", createdAt: 1 } as unknown as ChatMessage];
    const todos = wideApi.todos as ReturnType<typeof vi.fn>;
    const location = new LocationWatcher({ sharing: "off", geolocation: undefined, isVisible: () => true });
    const el = (status: ChatMessage["status"]) => (
      <Chat store={stubStore({ messages: at(status) })} location={location} api={wideApi} token="abcdef123456" face={DEFAULT_FACE} onFace={() => {}} onEffort={() => {}} onUnpair={() => {}} bundledChanges={NO_CHANGES} />
    );
    const { rerender } = render(el("running"));
    fireEvent.click(button("To-dos"));
    const before = todos.mock.calls.length;
    rerender(el("error"));
    expect(todos.mock.calls.length).toBe(before + 1);
  });

  it("becomes a sheet when the window narrows, still open, and docks again when it widens", () => {
    chat();
    fireEvent.click(button("To-dos"));
    setWide(false);
    expect(screen.getByRole("dialog", { name: "To-dos" })).toBeTruthy();
    setWide(true);
    expect(screen.getByRole("complementary", { name: "To-dos" })).toBeTruthy();
  });
});

describe("Chat chrome wiring", () => {
  it("the gear opens Settings, the avatar opens the Marlow sheet, one at a time", async () => {
    const location = new LocationWatcher({ sharing: "off", geolocation: undefined, isVisible: () => true });
    render(<Chat store={stubStore({ serverModel: "sonnet" })} location={location} api={api} token="abcdef123456" face={DEFAULT_FACE} onFace={() => {}} onEffort={() => {}} onUnpair={() => {}} bundledChanges={NO_CHANGES} />);
    expect(screen.queryByTestId("model-chip")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    const settings = screen.getByRole("dialog", { name: "Settings" });
    fireEvent.click(within(settings).getByRole("button", { name: "Server connection" }));
    expect(within(settings).getByText("123456")).toBeTruthy();
    fireEvent.click(within(settings).getByRole("button", { name: "Back" }));
    fireEvent.click(within(settings).getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Recent activity" }));
    const sheet = screen.getByRole("dialog", { name: "Marlow" });
    expect(within(sheet).getAllByRole("button").length).toBe(8); // the face, six panels and Done
    await screen.findByText(/Nothing yet/);
    fireEvent.click(within(sheet).getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("the working status (STA-1)", () => {
  const msg = (id: string, role: "user" | "assistant", status: ChatMessage["status"], text = ""): ChatMessage => ({
    id,
    role,
    status,
    text,
    createdAt: 0,
  });
  const chat = (messages: ChatMessage[], streams: Record<string, { text?: string; label?: string }> = {}) => {
    const store = stubStore({ messages });
    // Built once: the hooks compare snapshots by identity.
    const held = Object.fromEntries(Object.entries(streams).map(([id, s]) => [id, { text: "", marks: [], ...s }]));
    (store as unknown as { getStream: (id: string) => unknown }).getStream = (id) => held[id];
    const location = new LocationWatcher({ sharing: "off", geolocation: undefined, isVisible: () => true });
    return render(<Chat store={store} location={location} api={api} token="abcdef123456" face={DEFAULT_FACE} onFace={() => {}} onEffort={() => {}} onUnpair={() => {}} bundledChanges={NO_CHANGES} />);
  };
  /** Each status on screen: the row it is in, and what it says. */
  const statuses = () =>
    [...document.querySelectorAll(".working")].map((el) => [
      el.closest<HTMLElement>("[data-id]")?.dataset.id,
      el.querySelector(".working-label")?.textContent,
    ]);

  it("two messages out: one status, under the last row, saying what the older turn is doing", () => {
    const messages = [
      msg("u1", "user", "done", "read these"),
      msg("a1", "assistant", "running"),
      msg("u2", "user", "done", "and one more thing"),
      msg("a2", "assistant", "running"),
    ];
    chat(messages, { a1: { text: "Let me look.", label: "Writing a file…" } });
    expect(statuses()).toEqual([["a2", "Writing a file…"]]);
  });

  it("stays while the reply types", () => {
    chat([msg("u1", "user", "done", "hi"), msg("a1", "assistant", "running")], { a1: { text: "Hello" } });
    expect(statuses()).toEqual([["a1", "Writing…"]]);
  });

  it("says Thinking as soon as the turn is accepted, and nothing once it is done", () => {
    const { unmount } = chat([msg("u1", "user", "done", "hi"), msg("a1", "assistant", "running")]);
    expect(statuses()).toEqual([["a1", "Thinking…"]]);
    unmount();
    chat([msg("u1", "user", "done", "hi"), msg("a1", "assistant", "done", "Hello")]);
    expect(statuses()).toEqual([]);
  });

  it("is under the last row even when that row is not a reply in flight", () => {
    chat([msg("a1", "assistant", "running"), msg("c", "assistant", "done", "Your briefing")], { a1: { label: "Searching…" } });
    expect(statuses()).toEqual([["c", "Searching…"]]);
  });
});

function settings(over: Partial<SettingsProps> = {}) {
  const props: SettingsProps = {
    api,
    token: "tok-abcdef",
    reauthNeeded: false,
    queuePaused: false,
    effort: "low",
    serverModel: "sonnet",
    serverBuild: "main@abc1234",
    onEffort: vi.fn(),
    locationSharing: "off",
    locationStatus: "ok",
    onLocationSharing: vi.fn(),
    face: DEFAULT_FACE,
    onFace: vi.fn(),
    onUnpair: vi.fn(),
    onClose: vi.fn(),
    host: "marlow.tail1234.ts.net",
    webBuild: "deadbee",
    ...over,
  };
  return { ...render(<Settings {...props} />), props };
}

const rowValue = (section: string, label: string) =>
  within(screen.getByRole("region", { name: section })).getByText(label).nextElementSibling!.textContent;

const openPane = (row: string | RegExp) => fireEvent.click(screen.getByRole("button", { name: row }));

describe("settings", () => {
  it("Server connection: server, connection, and the last six characters of the token", () => {
    settings();
    openPane("Server connection");
    expect(rowValue("Server connection", "Server")).toBe("marlow.tail1234.ts.net");
    expect(rowValue("Server connection", "Connection")).toBe("Connected");
    expect(rowValue("Server connection", "Device")).toBe("abcdef");
    expect(screen.queryByText("tok-abcdef")).toBeNull();
  });

  it("Connection reads Paused, and Needs reauthorization above it", () => {
    const { rerender, props } = settings({ queuePaused: true });
    openPane("Server connection");
    expect(rowValue("Server connection", "Connection")).toBe("Paused");
    rerender(<Settings {...props} queuePaused reauthNeeded />);
    expect(rowValue("Server connection", "Connection")).toBe("Needs reauthorization");
  });

  it("Think time: the control reflects the effort and calls onEffort", () => {
    const { props } = settings({ effort: "medium" });
    const group = screen.getByRole("radiogroup", { name: "Think time" });
    expect(within(group).getAllByRole("radio").map((r) => r.textContent)).toEqual(["Quick", "Balanced", "Thorough"]);
    expect(within(group).getByRole("radio", { name: "Balanced" }).getAttribute("aria-checked")).toBe("true");
    fireEvent.click(within(group).getByRole("radio", { name: "Thorough" }));
    expect(props.onEffort).toHaveBeenCalledWith("high");
    expect(screen.getByText(/Longer think time helps with hard questions, but Marlow will take longer to respond\.$/)).toBeTruthy();
  });

  it("Model: the box's model is checked, and a pick goes to the box before it shows", async () => {
    const setModel = vi.fn().mockResolvedValue(undefined);
    const onModel = vi.fn();
    settings({ serverModel: "claude-sonnet-5-5", onModel, api: { ...api, setModel } as unknown as Api });
    const group = screen.getByRole("radiogroup", { name: "Model" });
    expect(within(group).getAllByRole("radio").map((r) => r.textContent)).toEqual(["Sonnet", "Opus"]);
    expect(within(group).getByRole("radio", { name: "Sonnet" }).getAttribute("aria-checked")).toBe("true");
    expect(screen.getByText(/^Opus has the best judgment but uses your plan's limits about twice as fast\.$/)).toBeTruthy();
    fireEvent.click(within(group).getByRole("radio", { name: "Opus" }));
    expect(setModel).toHaveBeenCalledWith("opus");
    await vi.waitFor(() => expect(onModel).toHaveBeenCalledWith("opus"));
    fireEvent.click(within(group).getByRole("radio", { name: "Sonnet" }));
    expect(setModel).toHaveBeenCalledTimes(1);
  });

  it("Model: a pick the box didn't take says so and changes nothing", async () => {
    const setModel = vi.fn().mockRejectedValue(new Error("offline"));
    const onModel = vi.fn();
    settings({ serverModel: "sonnet", onModel, api: { ...api, setModel } as unknown as Api });
    fireEvent.click(screen.getByRole("radio", { name: "Opus" }));
    expect(await screen.findByText("Couldn't change the model. Try again when Marlow is reachable.")).toBeTruthy();
    expect(onModel).not.toHaveBeenCalled();
    expect(screen.getByRole("radio", { name: "Sonnet" }).getAttribute("aria-checked")).toBe("true");
  });

  it("Location: the control reflects the setting and calls onLocationSharing", () => {
    const { props } = settings({ locationSharing: "approximate" });
    const group = screen.getByRole("radiogroup", { name: "Location" });
    expect(within(group).getAllByRole("radio").map((r) => r.textContent)).toEqual(["Off", "Approximate", "Precise"]);
    expect(within(group).getByRole("radio", { name: "Approximate" }).getAttribute("aria-checked")).toBe("true");
    expect(within(group).getByRole("radio", { name: "Off" }).getAttribute("aria-checked")).toBe("false");
    fireEvent.click(within(group).getByRole("radio", { name: "Precise" }));
    expect(props.onLocationSharing).toHaveBeenCalledWith("precise");
    expect(screen.getByText(/Approximate shares your area to about a kilometre; Precise shares your exact position/)).toBeTruthy();
  });

  it("Face: every face is offered, the current one is checked, a tap calls onFace", () => {
    const { props } = settings({ face: FACES[3] });
    // One row until asked: the grid took a screen of its own (Mike, 2026-10-28).
    const row = screen.getByRole("button", { name: /^Avatar/ });
    expect(row.textContent).toContain("Glasses");
    expect(screen.queryByRole("radiogroup", { name: "Avatar" })).toBeNull();
    fireEvent.click(row);
    const group = screen.getByRole("radiogroup", { name: "Avatar" });
    expect(within(group).getAllByRole("radio")).toHaveLength(FACES.length);
    expect(within(group).getByRole("radio", { name: "Face 4, glasses" }).getAttribute("aria-checked")).toBe("true");
    expect(within(group).getByRole("radio", { name: "Face 1, monocle" }).getAttribute("aria-checked")).toBe("false");
    const tile = within(group).getByRole("radio", { name: "Face 4, glasses" }).querySelector("img") as HTMLImageElement;
    expect(tile.style.transform).toBe(`scale(${FACES[3].large.zoom})`);
    fireEvent.click(within(group).getByRole("radio", { name: "Face 9, monocle" }));
    expect(props.onFace).toHaveBeenCalledWith(FACES[8]);
    expect(screen.queryByRole("radiogroup", { name: "Avatar" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Settings" })).toBeTruthy();
  });

  it("Location footer says so when the browser has blocked it, or has no location at all", () => {
    const { rerender, props } = settings({ locationSharing: "precise", locationStatus: "blocked" });
    expect(screen.getByText("Location is blocked for this site in the browser's settings.")).toBeTruthy();
    expect(screen.queryByText(/Sent with each message/)).toBeNull();
    rerender(<Settings {...props} locationStatus="unavailable" />);
    expect(screen.getByText("Location isn't available in this browser.")).toBeTruthy();
  });

  it("No model is checked, and the server build reads as a dash, before the first /health", () => {
    settings({ serverModel: null, serverBuild: null });
    const group = screen.getByRole("radiogroup", { name: "Model" });
    expect(within(group).getAllByRole("radio").map((r) => r.getAttribute("aria-checked"))).toEqual(["false", "false"]);
    openPane("About");
    expect(rowValue("Build", "Server")).toBe("—");
    expect(rowValue("Build", "App")).toBe("deadbee");
  });

  it("Unpair needs a confirmation, and Cancel does nothing", () => {
    const { props } = settings();
    openPane("Server connection");
    fireEvent.click(screen.getByRole("button", { name: "Unpair" }));
    expect(props.onUnpair).not.toHaveBeenCalled();
    const dialog = screen.getByRole("alertdialog", { name: "Unpair from Marlow?" });
    expect(dialog.textContent).toContain("Reconnecting needs a new pairing link");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(props.onUnpair).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Unpair" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Unpair" }));
    expect(props.onUnpair).toHaveBeenCalledTimes(1);
  });
});
