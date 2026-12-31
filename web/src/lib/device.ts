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
  if (/iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return "ipad";
  return /Android/.test(ua) ? "android" : "computer";
}
