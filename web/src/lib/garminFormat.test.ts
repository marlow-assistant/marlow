import { describe, expect, it } from "vitest";
import type { GarminStatus } from "./apiModels";
import {
  agoLabel,
  GARMIN_TURN_OFF_BODY,
  GARMIN_TURN_OFF_CONFIRM,
  GARMIN_TURN_OFF_TITLE,
  garminCanTurnOff,
  garminView,
  localDateLabel,
} from "./garminFormat";

// Saturday 2026-12-19 17:12 UTC, which is 12:12 in New York.
const clock = { now: Date.UTC(2026, 11, 19, 17, 12), timeZone: "America/New_York" };

const status = (over: Partial<GarminStatus> = {}): GarminStatus => ({
  key: "ok",
  lastCheck: "2026-12-19T17:00:00+00:00",
  lastOk: "2026-12-19T17:00:00+00:00",
  newestActivity: "2026-12-18T07:05:00",
  error: null,
  pausedUntil: null,
  backfilling: false,
  backfillStarted: null,
  stored: { days: 12, activities: 5, months: 0 },
  ...over,
});

const rows = (s: GarminStatus) => Object.fromEntries(garminView(s, clock).rows.map((r) => [r.label, r.value]));

describe("garminView headline and detail", () => {
  it("says it is syncing older data while a backfill runs", () => {
    expect(garminView(status({ backfilling: true }), clock).detail).toBe("Syncing older data…");
    expect(garminView(status({ backfilling: true }), clock).busy).toBe(true);
    expect(garminView(status(), clock).busy).toBe(false);
  });

  it("says how long the backfill has been running", () => {
    const v = garminView(status({ backfilling: true, backfillStarted: "2026-12-19T17:09:00+00:00" }), clock);
    expect(v.detail).toBe("Syncing older data, started 3 min ago");
  });

  it("a rate-limit pause outranks a backfill", () => {
    const v = garminView(status({ backfilling: true, error: "rate_limited", pausedUntil: null }), clock);
    expect(v.detail).toBe("Garmin asked Marlow to slow down.");
    expect(v.busy).toBe(false);
  });

  it("a working key is Connected with nothing to add", () => {
    const v = garminView(status(), clock);
    expect(v.headline).toBe("Connected");
    expect(v.detail).toBeNull();
  });

  it("a rejected key says so and how to make a new one", () => {
    const v = garminView(status({ key: "rejected" }), clock);
    expect(v.headline).toBe("Garmin no longer accepts the key");
    expect(v.detail).toBe(
      "Make a new key in Garmin Connect on the web (Settings, Personal API token) and add it on the Marlow server.",
    );
  });

  it("no key is Not connected, with where one is added", () => {
    const v = garminView(status({ key: "missing", lastCheck: null, lastOk: null, newestActivity: null }), clock);
    expect(v.headline).toBe("Not connected");
    expect(v.detail).toBe(
      "A Garmin Personal API key is added on the Marlow server. Marlow then checks Garmin every half hour during your day.",
    );
  });

  it("a rate limit gives the time checking resumes, in the user's zone", () => {
    const v = garminView(status({ error: "rate_limited", pausedUntil: "2026-12-19T22:30:00+00:00" }), clock);
    expect(v.headline).toBe("Connected");
    expect(v.detail).toBe("Garmin asked Marlow to slow down. Checking resumes at 5:30 PM.");
  });

  it("names the day when the pause ends on another one", () => {
    const v = garminView(status({ error: "rate_limited", pausedUntil: "2026-12-20T12:00:00+00:00" }), clock);
    expect(v.detail).toBe("Garmin asked Marlow to slow down. Checking resumes at Sun 7:00 AM.");
  });

  it("a rate limit with no time still says the first half", () => {
    const v = garminView(status({ error: "rate_limited" }), clock);
    expect(v.detail).toBe("Garmin asked Marlow to slow down.");
  });

  it("an unreachable Garmin says it will try again", () => {
    const v = garminView(status({ error: "unavailable" }), clock);
    expect(v.headline).toBe("Connected");
    expect(v.detail).toBe("Couldn't reach Garmin at the last check. Marlow tries again within half an hour.");
  });

  it("a rejected key outranks an error line", () => {
    const v = garminView(status({ key: "rejected", error: "unavailable" }), clock);
    expect(v.headline).toBe("Garmin no longer accepts the key");
    expect(v.detail).toMatch(/^Make a new key/);
  });

  it("a status this build can't read stays neutral", () => {
    const v = garminView(status({ key: "unknown" }), clock);
    expect(v.headline).toBe("Status unknown");
    expect(v.detail).toBeNull();
  });
});

describe("garminView rows", () => {
  it("shows when it last checked, the newest activity and what is stored, one kind a row", () => {
    expect(garminView(status(), clock).rows).toEqual([
      { label: "Last checked", value: "12 min ago" },
      { label: "Newest activity", value: "Fri 18 Dec" },
      { label: "Daily health", value: "12 days" },
      { label: "Recent workouts", value: "5" },
    ]);
  });

  it("adds monthly summaries only when there are some", () => {
    const r = rows(status({ stored: { days: 90, activities: 8, months: 19 } }));
    expect(r["Daily health"]).toBe("90 days");
    expect(r["Recent workouts"]).toBe("8");
    expect(r["Monthly summaries"]).toBe("19 months");
  });

  it("uses the singular for one", () => {
    const r = rows(status({ stored: { days: 1, activities: 1, months: 1 } }));
    expect([r["Daily health"], r["Monthly summaries"]]).toEqual(["1 day", "1 month"]);
  });

  it("leaves out a row whose value is null", () => {
    const r = rows(status({ lastCheck: null, newestActivity: null }));
    expect(Object.keys(r)).toEqual(["Daily health", "Recent workouts"]);
  });

  it("says Nothing stored when nothing is", () => {
    const r = rows(status({ stored: { days: 0, activities: 0, months: 0 } }));
    expect(r.Stored).toBe("Nothing stored");
    expect(r["Daily health"]).toBeUndefined();
  });
});

describe("agoLabel", () => {
  const ago = (ms: number) => agoLabel(new Date(clock.now - ms).toISOString(), clock.now);
  it("walks from just now up through minutes, hours and days", () => {
    expect(ago(20_000)).toBe("just now");
    expect(ago(60_000)).toBe("1 min ago");
    expect(ago(59 * 60_000)).toBe("59 min ago");
    expect(ago(3 * 3_600_000)).toBe("3 hr ago");
    expect(ago(25 * 3_600_000)).toBe("1 day ago");
    expect(ago(4 * 86_400_000)).toBe("4 days ago");
  });

  it("calls a time in the future just now, and a bad string nothing", () => {
    expect(agoLabel(new Date(clock.now + 5 * 60_000).toISOString(), clock.now)).toBe("just now");
    expect(agoLabel("garbage", clock.now)).toBeNull();
  });
});

describe("localDateLabel", () => {
  it("reads the date as the wall clock it is, with no zone conversion", () => {
    expect(localDateLabel("2026-12-18T07:05:00")).toBe("Fri 18 Dec");
    expect(localDateLabel("2026-12-18T23:59:00")).toBe("Fri 18 Dec");
    expect(localDateLabel("2027-01-01T00:00:00")).toBe("Fri 1 Jan");
  });

  it("is null for what isn't a date", () => {
    expect(localDateLabel("last Thursday")).toBeNull();
  });
});

describe("turning off", () => {
  it("is offered while a key is set, even a dead one, or while anything is stored", () => {
    const none = { days: 0, activities: 0, months: 0 };
    expect(garminCanTurnOff(status())).toBe(true);
    expect(garminCanTurnOff(status({ key: "rejected", stored: none }))).toBe(true);
    expect(garminCanTurnOff(status({ key: "missing", stored: { ...none, days: 2 } }))).toBe(true);
    expect(garminCanTurnOff(status({ key: "missing", stored: { ...none, months: 1 } }))).toBe(true);
    expect(garminCanTurnOff(status({ key: "missing", stored: none }))).toBe(false);
  });

  it("words the confirmation", () => {
    expect(GARMIN_TURN_OFF_TITLE).toBe("Turn off Garmin?");
    expect(GARMIN_TURN_OFF_BODY).toBe(
      "Marlow deletes the Garmin data it has stored and removes the key, so syncing stops. Adding Garmin again is done on the Marlow server.",
    );
    expect(GARMIN_TURN_OFF_CONFIRM).toBe("Turn off and delete");
  });
});
