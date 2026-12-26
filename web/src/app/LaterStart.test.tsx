// "Weekends and holidays" under Your day (docs/tasks/later-start.md).
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { TransportError, type Api } from "../lib/api";
import type { DayTimes, HolidayCountry } from "../lib/dayFormat";
import { DEFAULT_FACE } from "../lib/faces";
import { Settings } from "./Settings";

afterEach(cleanup);

const COUNTRIES: HolidayCountry[] = [
  {
    code: "CA",
    name: "Canada",
    aboutUrl: "https://example.test/ca",
    regions: [{ code: "CA-AB", name: "Alberta", optional: ["Boxing Day", "Easter Monday"] }],
  },
  {
    code: "GB",
    name: "United Kingdom",
    aboutUrl: "https://example.test/gb",
    regions: [{ code: "GB-ENG", name: "England", optional: [] }],
  },
];
const OFF: DayTimes = {
  dayStart: "08:00", dayEnd: "23:00", checkinEveryHours: 3, renudge: true,
  lateStart: "off", holidayRegion: "none", optionalHolidays: false,
};
const ON: DayTimes = { ...OFF, lateStart: "09:00", holidayRegion: "CA-AB" };

function open(day: DayTimes, extra: Partial<Api> = {}) {
  const api = { dayTimes: vi.fn().mockResolvedValue(day), holidays: vi.fn().mockResolvedValue(COUNTRIES), ...extra };
  render(
    <Settings
      api={api as unknown as Api} token="tok-abcdef" reauthNeeded={false} queuePaused={false} effort="low"
      serverModel={null} serverBuild={null} onEffort={vi.fn()} locationSharing="off" locationStatus="ok"
      onLocationSharing={vi.fn()} face={DEFAULT_FACE} onFace={vi.fn()} onUnpair={vi.fn()} onClose={vi.fn()}
      host="marlow.test" webBuild="deadbee"
    />,
  );
  return api;
}

const row = () => screen.findByRole("button", { name: /^Weekends and holidays/ });
const enter = async () => fireEvent.click(await row());
const start = () => screen.getByLabelText("Start later") as HTMLInputElement;
const region = () => screen.findByLabelText("Holidays") as Promise<HTMLSelectElement>;
const optional = () => screen.queryByLabelText("Include optional holidays") as HTMLInputElement | null;

describe("Settings › Your day › Weekends and holidays", () => {
  it("a box that predates it has no row", async () => {
    open({ ...OFF, lateStart: null, holidayRegion: null, optionalHolidays: null });
    await screen.findByLabelText("Starts");
    expect(screen.queryByRole("button", { name: /^Weekends and holidays/ })).toBeNull();
  });

  it("off shows only the switch, and turning it on sends a time", async () => {
    const setDayTimes = vi.fn().mockResolvedValue({ ...OFF, lateStart: "09:00" });
    open(OFF, { setDayTimes });
    expect((await row()).textContent).toContain("Off");
    await enter();
    expect(start().checked).toBe(false);
    expect(screen.queryByLabelText("Not before")).toBeNull();
    fireEvent.click(start());
    expect(setDayTimes.mock.calls[0][0]).toEqual({ late_start: "09:00" });
    await waitFor(() => expect((screen.getByLabelText("Not before") as HTMLInputElement).value).toBe("09:00"));
    expect((await region()).value).toBe("none");
    expect(optional()).toBeNull();
    expect(screen.getByText(/Until then, only weekends count/)).toBeTruthy();
  });

  it("the time and the region each send only themselves", async () => {
    const setDayTimes = vi.fn().mockImplementation(async (u: Record<string, string>) =>
      u.late_start ? { ...ON, lateStart: u.late_start } : { ...ON, holidayRegion: u.holiday_region });
    open(ON, { setDayTimes });
    await enter();
    fireEvent.change(screen.getByLabelText("Not before"), { target: { value: "10:15" } });
    fireEvent.change(await region(), { target: { value: "GB-ENG" } });
    expect(setDayTimes.mock.calls.map((c) => c[0])).toEqual([{ late_start: "10:15" }, { holiday_region: "GB-ENG" }]);
  });

  it("optional is opt-in, says what it adds, and links to more", async () => {
    const setDayTimes = vi.fn().mockResolvedValue({ ...ON, optionalHolidays: true });
    open(ON, { setDayTimes });
    await enter();
    await region();
    expect(optional()!.checked).toBe(false);
    expect(screen.getByText(/Optional holidays in Alberta: Boxing Day and Easter Monday\./)).toBeTruthy();
    const link = screen.getByRole("link", { name: "Read about holidays in Canada" });
    expect(link.getAttribute("href")).toBe("https://example.test/ca");
    expect(link.getAttribute("target")).toBe("_blank");
    fireEvent.click(optional()!);
    expect(setDayTimes.mock.calls[0][0]).toEqual({ optional_holidays: true });
    await waitFor(() => expect(optional()!.checked).toBe(true));
  });

  it("a region with none has no switch and says so", async () => {
    open({ ...ON, holidayRegion: "GB-ENG" });
    await enter();
    await region();
    expect(optional()).toBeNull();
    expect(screen.getByText("England has bank holidays only, no optional ones.")).toBeTruthy();
  });

  it("a failed save shows in the pane and puts the choice back", async () => {
    open(ON, { setDayTimes: vi.fn().mockRejectedValue(new TransportError("offline")) });
    await enter();
    await region();
    fireEvent.click(optional()!);
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe("Couldn't save. Check your connection."));
    expect(optional()!.checked).toBe(false);
  });

  it("without the list, the time still works and the pane says so", async () => {
    open(ON, { holidays: vi.fn().mockRejectedValue(new TransportError("offline")) });
    await enter();
    expect(await screen.findByText("Couldn't load the list of holidays.")).toBeTruthy();
    expect((screen.getByLabelText("Not before") as HTMLInputElement).value).toBe("09:00");
    expect(screen.queryByLabelText("Holidays")).toBeNull();
  });
});
