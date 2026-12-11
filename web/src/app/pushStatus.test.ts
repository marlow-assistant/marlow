// Push status (docs/tasks/push-status.md): the client tells the box what only
// it can see (permission, whether subscribing worked, and why not), so a
// silent failure on a phone far away shows in deploy/devices.sh.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Api, HttpError } from "../lib/api";
import { enablePush, resetPushStateForTests, syncPushSubscription } from "./push";

let permission: NotificationPermission;
let subscribe: () => Promise<unknown>;

function install() {
  vi.stubGlobal("PushManager", function PushManager() {});
  vi.stubGlobal("Notification", {
    get permission() {
      return permission;
    },
    requestPermission: async () => {
      permission = "denied";
      return permission;
    },
  });
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: { ready: Promise.resolve({ pushManager: { getSubscription: async () => null, subscribe: () => subscribe() } }) },
  });
}

function api(over: Partial<Api> = {}): Api {
  return {
    webPushKey: vi.fn(async () => "BAAA"),
    registerWebPush: vi.fn(async () => undefined),
    reportPushState: vi.fn(async () => undefined),
    ...over,
  } as unknown as Api;
}

const reported = (a: Api) => (a.reportPushState as ReturnType<typeof vi.fn>).mock.calls.map((c) => c[0]);

beforeEach(() => {
  permission = "granted";
  subscribe = async () => ({ toJSON: () => ({ endpoint: "https://fcm.googleapis.com/x", keys: {} }) });
  resetPushStateForTests();
  install();
});

afterEach(() => {
  vi.unstubAllGlobals();
  delete (navigator as unknown as Record<string, unknown>).serviceWorker;
});

describe("push status", () => {
  it("a launch that registers says so", async () => {
    const a = api();
    await syncPushSubscription(a);
    expect(reported(a)).toEqual([{ client: "web", permission: "granted", subscribed: true, error: null }]);
  });

  it("a launch without permission reports it, and subscribes to nothing", async () => {
    permission = "default";
    const a = api();
    await syncPushSubscription(a);
    expect(reported(a)).toEqual([{ client: "web", permission: "default", subscribed: false, error: null }]);
    expect(a.registerWebPush).not.toHaveBeenCalled();
  });

  it("a push service that refuses the browser is named", async () => {
    subscribe = async () => Promise.reject(new DOMException("Registration failed - push service error", "AbortError"));
    const a = api();
    await syncPushSubscription(a);
    expect(reported(a)).toEqual([{
      client: "web", permission: "granted", subscribed: false,
      error: "AbortError: Registration failed - push service error",
    }]);
  });

  it("a box that refuses the subscription is named", async () => {
    const a = api({ registerWebPush: vi.fn(async () => Promise.reject(new HttpError(400, "invalid web push subscription"))) });
    await syncPushSubscription(a);
    expect(reported(a)[0]).toMatchObject({ subscribed: false, error: "HttpError: Server error 400: invalid web push subscription" });
  });

  it("a browser with no push says so", async () => {
    vi.stubGlobal("PushManager", undefined);
    delete (window as unknown as Record<string, unknown>).PushManager;
    const a = api();
    await syncPushSubscription(a);
    expect(reported(a)).toEqual([{ client: "web", permission: "unsupported", subscribed: false, error: null }]);
  });

  it("turning it on and being refused at the browser's prompt is reported", async () => {
    permission = "default";
    const a = api();
    await enablePush(a);
    expect(reported(a).at(-1)).toEqual({ client: "web", permission: "denied", subscribed: false, error: null });
  });

  it("a report the box can't take changes nothing", async () => {
    const a = api({ reportPushState: vi.fn(async () => Promise.reject(new Error("offline"))) });
    await expect(syncPushSubscription(a)).resolves.toBe(true);
  });
});

describe("Api.reportPushState", () => {
  it("posts the report to /v1/device/push-state", async () => {
    const calls: { path: string; method?: string; body: unknown }[] = [];
    const a = new Api({
      getToken: () => "tok",
      fetch: async (input, init) => {
        calls.push({ path: input, method: init?.method, body: JSON.parse(init?.body as string) });
        return new Response(JSON.stringify({ ok: true }), { headers: { "Content-Type": "application/json" } });
      },
    });
    const report = { client: "web", permission: "granted", subscribed: true, error: null } as const;
    await a.reportPushState(report);
    expect(calls).toEqual([{ path: "/v1/device/push-state", method: "POST", body: report }]);
  });
});
