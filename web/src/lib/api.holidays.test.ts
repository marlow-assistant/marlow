import { describe, expect, it } from "vitest";
import { holidayHint, lateStartSummary, type HolidayCountry } from "./dayFormat";
import { decodeDayTimes, decodeHolidays } from "./api";

const region = (names: string[]): HolidayCountry[] => [
  { code: "US", name: "United States", aboutUrl: "https://e.test", regions: [{ code: "US-TX", name: "Texas", optional: names }] },
];

describe("the later start on the wire", () => {
  const day = { day_start: "08:00", day_end: "23:00" };
  it("reads the three fields, and null from a box without them", () => {
    expect(decodeDayTimes({ ...day, late_start: "09:00", holiday_region: "CA-AB", optional_holidays: true })).toMatchObject({
      lateStart: "09:00", holidayRegion: "CA-AB", optionalHolidays: true,
    });
    expect(decodeDayTimes({ ...day, late_start: "off", holiday_region: "none", optional_holidays: false }).lateStart).toBe("off");
    expect(decodeDayTimes(day)).toMatchObject({ lateStart: null, holidayRegion: null, optionalHolidays: null });
    expect(decodeDayTimes({ ...day, late_start: "soon" }).lateStart).toBeNull();
  });

  it("reads the region list and drops a link that isn't https", () => {
    const body = (url: string) => ({
      countries: [{ code: "CA", name: "Canada", about_url: url, regions: [{ code: "CA-AB", name: "Alberta", optional: ["Boxing Day"] }] }],
    });
    expect(decodeHolidays(body("https://e.test/x"))[0]).toEqual({
      code: "CA", name: "Canada", aboutUrl: "https://e.test/x", regions: [{ code: "CA-AB", name: "Alberta", optional: ["Boxing Day"] }],
    });
    expect(decodeHolidays(body("javascript:alert(1)"))[0].aboutUrl).toBe("");
    expect(() => decodeHolidays({})).toThrow();
  });
});

describe("the later start in words", () => {
  it("names the time, or Off", () => {
    expect(lateStartSummary("off")).toBe("Off");
    expect(lateStartSummary("09:30", "en-US")).toMatch(/^9:30\sAM$/);
    expect(lateStartSummary("21:30", "en-GB")).toBe("21:30");
  });

  it("cuts a long list short", () => {
    const names = ["A", "B", "C", "D", "E", "F", "G", "H"];
    expect(holidayHint(region(names), "US-TX").text).toContain("Texas: A, B, C, D, E and 3 more.");
    expect(holidayHint(region(names.slice(0, 6)), "US-TX").text).toContain("Texas: A, B, C, D, E and F.");
    expect(holidayHint(region(["A"]), "US-TX").text).toContain("Texas: A.");
  });

  it("a region the list doesn't have reads as none chosen", () => {
    expect(holidayHint(region([]), "XX-YY")).toEqual(holidayHint(region([]), "none"));
    expect(holidayHint(region([]), "none").link).toBeNull();
  });
});
