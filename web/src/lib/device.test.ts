import { afterEach, describe, expect, it, vi } from "vitest";
import { deviceKind } from "./device";

const UA = {
  iphone: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1",
  mac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15",
  android: "Mozilla/5.0 (Linux; Android 15; Pixel 7) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36",
  windows: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
};

function on(ua: string, touchPoints = 0) {
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(ua);
  Object.defineProperty(navigator, "maxTouchPoints", { configurable: true, value: touchPoints });
}

afterEach(() => {
  vi.restoreAllMocks();
  Reflect.deleteProperty(navigator, "maxTouchPoints");
});

describe("deviceKind", () => {
  it.each([
    ["iphone", UA.iphone, 5],
    // iPadOS says it is a Mac; only its touch points give it away.
    ["ipad", UA.mac, 5],
    ["computer", UA.mac, 0],
    ["android", UA.android, 5],
    // A touchscreen laptop.
    ["computer", UA.windows, 10],
  ])("%s", (kind, ua, touch) => {
    on(ua, touch);
    expect(deviceKind()).toBe(kind);
  });
});
