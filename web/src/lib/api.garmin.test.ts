// The Garmin status calls (docs/tasks/garmin-sync.md, "Both clients"): the
// decoder is tolerant, and a box too old to have the route reads as "not
// available" rather than as an error.
import { describe, expect, it } from "vitest";
import { decodeGarminStatus } from "./apiModels";
import { Api, HttpError, TransportError } from "./api";

const WIRE = {
  key: "ok",
  last_check: "2026-12-19T17:00:00+00:00",
  last_ok: "2026-12-19T17:00:00+00:00",
  newest_activity: "2026-12-18T07:05:00",
  error: null,
  paused_until: null,
  backfilling: false,
  backfill_started: null,
  stored: { days: 12, activities: 5, months: 0 },
};

describe("decodeGarminStatus", () => {
  it("decodes the whole answer", () => {
    expect(decodeGarminStatus(WIRE)).toEqual({
      key: "ok",
      lastCheck: "2026-12-19T17:00:00+00:00",
      lastOk: "2026-12-19T17:00:00+00:00",
      newestActivity: "2026-12-18T07:05:00",
      error: null,
      pausedUntil: null,
      backfilling: false,
      backfillStarted: null,
      stored: { days: 12, activities: 5, months: 0 },
    });
  });

  it("keeps a backfill in progress, and reads anything but true as none", () => {
    expect(decodeGarminStatus({ ...WIRE, backfilling: true }).backfilling).toBe(true);
    expect(decodeGarminStatus({ ...WIRE, backfilling: "yes" }).backfilling).toBe(false);
    expect(decodeGarminStatus({ ...WIRE, backfilling: true, backfill_started: "2026-12-20T06:50:00+00:00" })
      .backfillStarted).toBe("2026-12-20T06:50:00+00:00");
  });

  it("keeps a rate-limit pause", () => {
    const s = decodeGarminStatus({ ...WIRE, error: "rate_limited", paused_until: "2026-12-20T07:00:00+00:00" });
    expect(s.error).toBe("rate_limited");
    expect(s.pausedUntil).toBe("2026-12-20T07:00:00+00:00");
  });

  it("reads nulls and absent fields as nothing yet", () => {
    const s = decodeGarminStatus({ key: "missing" });
    expect(s).toEqual({
      key: "missing",
      lastCheck: null,
      lastOk: null,
      newestActivity: null,
      error: null,
      pausedUntil: null,
      backfilling: false,
      backfillStarted: null,
      stored: { days: 0, activities: 0, months: 0 },
    });
  });

  it("makes an unknown key neutral and an unknown error nothing", () => {
    const s = decodeGarminStatus({ ...WIRE, key: "revoked_by_aliens", error: "teapot" });
    expect(s.key).toBe("unknown");
    expect(s.error).toBeNull();
  });

  it("zeroes counts that are missing or not numbers", () => {
    const s = decodeGarminStatus({ ...WIRE, stored: { days: "many", activities: 5.0 } });
    expect(s.stored).toEqual({ days: 0, activities: 5, months: 0 });
    expect(decodeGarminStatus({ ...WIRE, stored: null }).stored).toEqual({ days: 0, activities: 0, months: 0 });
  });

  it("survives a body that is not an object", () => {
    expect(decodeGarminStatus("nope").key).toBe("unknown");
    expect(decodeGarminStatus(null).stored.days).toBe(0);
  });
});

function harness(status: number, body: unknown) {
  const calls: { path: string; method: string }[] = [];
  const api = new Api({
    getToken: () => "tok",
    fetch: async (input, init) => {
      calls.push({ path: input, method: init?.method ?? "GET" });
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    },
  });
  return { api, calls };
}

describe("Api › Garmin", () => {
  it("reads GET /v1/garmin, decoded", async () => {
    const { api, calls } = harness(200, WIRE);
    const s = await api.garminStatus();
    expect(calls).toEqual([{ path: "/v1/garmin", method: "GET" }]);
    expect(s).toMatchObject({ key: "ok", stored: { days: 12, activities: 5, months: 0 } });
  });

  it("turns off with DELETE /v1/garmin and answers the status that remains", async () => {
    const { api, calls } = harness(200, { ...WIRE, key: "missing", stored: { days: 0, activities: 0, months: 0 } });
    const s = await api.turnOffGarmin();
    expect(calls).toEqual([{ path: "/v1/garmin", method: "DELETE" }]);
    expect(s).toMatchObject({ key: "missing", stored: { days: 0 } });
  });

  it("reads a 404 from an older box as not available, for both calls", async () => {
    const { api } = harness(404, { detail: "Not Found" });
    expect(await api.garminStatus()).toBeNull();
    expect(await api.turnOffGarmin()).toBeNull();
  });

  it("still throws anything else", async () => {
    await expect(harness(500, {}).api.garminStatus()).rejects.toBeInstanceOf(HttpError);
    const down = new Api({
      getToken: () => "tok",
      fetch: async () => {
        throw new Error("offline");
      },
    });
    await expect(down.garminStatus()).rejects.toBeInstanceOf(TransportError);
  });
});
