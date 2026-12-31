// What this message is being sent from (docs/tasks/device-context.md). Broad
// kinds only: never a name or a model.

export type DeviceKind = "iphone" | "ipad" | "android" | "computer";

export interface OutgoingDevice {
  kind: DeviceKind;
  app: "web";
  /** Whether panels open beside the chat (app/Dock.tsx). */
  wide: boolean;
}

export function deviceKind(): DeviceKind {
  const ua = navigator.userAgent;
  // Checked first: every iOS user agent says "like Mac OS X", and iPadOS asks
  // for desktop sites by default and then claims to be a Mac outright; only
  // touch points give it away.
  if (/iPhone/.test(ua)) return "iphone";
  if (/iPad/.test(ua)) return "ipad";
  if (/Android/.test(ua)) return "android";
  const touch = navigator.maxTouchPoints > 1;
  // An iPhone asked for the desktop site says Mac too; its screen is smaller
  // than any iPad's.
  if (/Macintosh/.test(ua) && touch) return Math.min(screen.width, screen.height) < 600 ? "iphone" : "ipad";
  // Chrome's desktop site, the default on larger Android tablets, says Linux
  // and drops "Android". A touchscreen laptop's main pointer is its trackpad.
  const coarse = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;
  if (/Linux/.test(ua) && touch && coarse) return "android";
  return "computer";
}
