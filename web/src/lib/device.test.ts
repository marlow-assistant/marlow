import { afterEach, describe, expect, it, vi } from "vitest";
import { deviceKind } from "./device";

const UA = {
  iphone: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1",
  mac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15",
  android: "Mozilla/5.0 (Linux; Android 15; Pixel 7) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36",
  linux: "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
  windows: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
};

function on(ua: string, touchPoints: number, coarse: boolean, shortSide: number) {
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: q === "(pointer: coarse)" && coarse }));
  vi.stubGlobal("screen", { width: shortSide, height: 1200 });
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(ua);
  Object.defineProperty(navigator, "maxTouchPoints", { configurable: true, value: touchPoints });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "maxTouchPoints");
});

describe("deviceKind", () => {
  it.each([
    ["iphone", UA.iphone, 5, true, 390],
    // iPadOS says it is a Mac; only its touch points give it away.
    ["ipad", UA.mac, 5, true, 820],
    // So does an iPhone asked for the desktop site.
    ["iphone", UA.mac, 5, true, 390],
    ["computer", UA.mac, 0, false, 900],
    ["android", UA.android, 5, true, 412],
    // Chrome's desktop site, the default on larger Android tablets.
    ["android", UA.linux, 5, true, 800],
    // Touchscreen laptops: the trackpad is the main pointer.
    ["computer", UA.linux, 10, false, 1080],
    ["computer", UA.windows, 10, false, 1080],
  ] as const)("%s %#", (kind, ua, touch, coarse, shortSide) => {
    on(ua, touch, coarse, shortSide);
    expect(deviceKind()).toBe(kind);
  });
});
