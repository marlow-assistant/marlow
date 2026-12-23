// The Garmin row in Settings (docs/tasks/garmin-sync.md, "Both clients").
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HttpError, type Api } from "../lib/api";
import type { GarminStatus } from "../lib/apiModels";
import { DEFAULT_FACE } from "../lib/faces";
import { Settings } from "./Settings";

afterEach(cleanup);

const NONE = { days: 0, activities: 0, months: 0 };
const OK: GarminStatus = {
  key: "ok",
  lastCheck: new Date(Date.now() - 12 * 60_000).toISOString(),
  lastOk: new Date(Date.now() - 12 * 60_000).toISOString(),
  newestActivity: "2026-12-18T07:05:00",
  error: null,
  pausedUntil: null,
  backfilling: false,
  backfillStarted: null,
  stored: { days: 12, activities: 5, months: 0 },
};
const OFF: GarminStatus = { ...OK, key: "missing", lastCheck: null, lastOk: null, newestActivity: null, stored: NONE };

function open(api: Partial<Api>) {
  render(
    <Settings
      api={api as Api}
      token="tok-abcdef"
      reauthNeeded={false}
      queuePaused={false}
      effort="low"
      serverModel="sonnet"
      serverBuild="main@abc1234"
      onEffort={() => {}}
      locationSharing="off"
      locationStatus="ok"
      onLocationSharing={() => {}}
      face={DEFAULT_FACE}
      onFace={() => {}}
      onUnpair={() => {}}
      onClose={() => {}}
      host="marlow.test"
      webBuild="deadbee"
      voiceEngine={null}
    />,
  );
}

const garminRow = () => screen.findByRole("button", { name: /^Garmin/ });

describe("Settings › Garmin", () => {
  it("keeps checking after one failed check during a backfill", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const running = { ...OK, backfilling: true, backfillStarted: new Date(Date.now() - 3 * 60_000).toISOString() };
      const garminStatus = vi
        .fn()
        .mockResolvedValueOnce(running)
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValue(OK);
      open({ garminStatus });
      fireEvent.click(await garminRow());
      await vi.advanceTimersByTimeAsync(15_000);
      expect(screen.getByLabelText("Syncing")).toBeTruthy(); // kept what was shown
      await vi.advanceTimersByTimeAsync(15_000);
      await waitFor(() => expect(screen.queryByText(/Syncing older data/)).toBeNull());
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows a spinner while a backfill runs and checks again until it ends", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const running = { ...OK, backfilling: true, backfillStarted: new Date(Date.now() - 3 * 60_000).toISOString() };
      const garminStatus = vi.fn().mockResolvedValueOnce(running).mockResolvedValue(OK);
      open({ garminStatus });
      fireEvent.click(await garminRow());
      expect(screen.getByText("Syncing older data, started 3 min ago")).toBeTruthy();
      expect(screen.getByLabelText("Syncing")).toBeTruthy();
      await vi.advanceTimersByTimeAsync(15_000);
      await waitFor(() => expect(screen.queryByText(/Syncing older data/)).toBeNull());
      expect(screen.queryByLabelText("Syncing")).toBeNull();
      const calls = garminStatus.mock.calls.length;
      await vi.advanceTimersByTimeAsync(60_000);
      expect(garminStatus.mock.calls.length).toBe(calls); // no polling once it's done
    } finally {
      vi.useRealTimers();
    }
  });

  it("has no row on a box that doesn't know Garmin (404)", async () => {
    // Held open, so the check before the answer doesn't race it.
    let answer!: (status: null) => void;
    const garminStatus = vi.fn(() => new Promise<null>((resolve) => (answer = resolve)));
    open({ garminStatus });
    expect(garminStatus).toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: /^Garmin/ })).toBeNull(); // no row that then vanishes
    await act(async () => answer(null));
    expect(screen.queryByRole("button", { name: /^Garmin/ })).toBeNull();
  });

  it("has no row where the api has no such call, as in the other panes' tests", () => {
    open({});
    expect(screen.queryByRole("button", { name: /^Garmin/ })).toBeNull();
  });

  it("names the state on the row and opens a pane with the facts", async () => {
    open({ garminStatus: async () => OK });
    const row = await garminRow();
    expect(row.textContent).toContain("Connected");
    fireEvent.click(row);
    expect(screen.getByRole("heading", { name: "Garmin" })).toBeTruthy();
    expect(screen.getByText("Last checked").nextElementSibling!.textContent).toBe("12 min ago");
    expect(screen.getByText("Newest activity").nextElementSibling!.textContent).toBe("Fri 18 Dec");
    expect(screen.getByText("Daily health").nextElementSibling!.textContent).toBe("12 days");
    expect(screen.getByText("Recent workouts").nextElementSibling!.textContent).toBe("5");
    expect(screen.getByText(/kept for 90 days, then turned into monthly summaries/)).toBeTruthy();
  });

  it("says quietly when it could not load, for any failure but a 404", async () => {
    open({ garminStatus: async () => Promise.reject(new HttpError(500, null)) });
    fireEvent.click(await garminRow());
    expect(screen.getByText("Couldn't load Garmin status")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Turn off and delete Garmin data" })).toBeNull();
  });

  it("offers no turn-off when nothing is set or stored", async () => {
    open({ garminStatus: async () => OFF });
    fireEvent.click(await garminRow());
    expect(screen.getByRole("heading", { name: "Not connected" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Turn off and delete Garmin data" })).toBeNull();
  });

  it("asks before turning off, and Cancel deletes nothing", async () => {
    const turnOffGarmin = vi.fn(async () => OFF);
    open({ garminStatus: async () => OK, turnOffGarmin });
    fireEvent.click(await garminRow());
    fireEvent.click(screen.getByRole("button", { name: "Turn off and delete Garmin data" }));
    const dialog = screen.getByRole("alertdialog", { name: "Turn off Garmin?" });
    expect(within(dialog).getByText(/Marlow deletes the Garmin data it has stored/)).toBeTruthy();
    expect(turnOffGarmin).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(turnOffGarmin).not.toHaveBeenCalled();
  });

  it("deletes on confirm and shows the status that comes back", async () => {
    const turnOffGarmin = vi.fn(async () => OFF);
    open({ garminStatus: async () => OK, turnOffGarmin });
    fireEvent.click(await garminRow());
    fireEvent.click(screen.getByRole("button", { name: "Turn off and delete Garmin data" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Turn off and delete" }));
    expect(turnOffGarmin).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    await waitFor(() => expect(screen.getByText(/A Garmin Personal API key is added on the Marlow server/)).toBeTruthy());
    expect(screen.queryByRole("button", { name: "Turn off and delete Garmin data" })).toBeNull();
  });

  it("says so when the delete failed, and keeps what it knew", async () => {
    const turnOffGarmin = vi.fn(async () => Promise.reject(new Error("offline")));
    open({ garminStatus: async () => OK, turnOffGarmin });
    fireEvent.click(await garminRow());
    fireEvent.click(screen.getByRole("button", { name: "Turn off and delete Garmin data" }));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Turn off and delete" }));
    await waitFor(() => expect(screen.getByText("Couldn't turn off Garmin. Try again.")).toBeTruthy());
    expect(screen.getByText("12 days")).toBeTruthy();
  });
});
