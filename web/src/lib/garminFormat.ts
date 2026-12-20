// Every word on the Garmin row and pane (docs/tasks/garmin-sync.md, "Both
// clients"). The server sends facts (a key state, an error code, ISO times,
// counts); this is where they become sentences, so a wording tweak never needs
// a box deploy. Port target: ios GarminFormat.swift.
//
// Time zone and clock are injected (`timeZone` is an IANA name, `now` is epoch
// ms), like usageFormat.ts, so tests pin them.

import type { GarminStatus } from "./apiModels";

export interface GarminClock {
  timeZone: string;
  /** Epoch ms. */
  now: number;
}

export const GARMIN_TURN_OFF_LABEL = "Turn off and delete Garmin data";
export const GARMIN_TURN_OFF_TITLE = "Turn off Garmin?";
export const GARMIN_TURN_OFF_BODY =
  "Marlow deletes the Garmin data it has stored and removes the key, so syncing stops. Adding Garmin again is done on the Marlow server.";
export const GARMIN_TURN_OFF_CONFIRM = "Turn off and delete";
/** Under the stored rows. A day is folded on its own once it is 90 days old,
 * so a month's summary fills in a day at a time. */
export const GARMIN_RETENTION_NOTE = "Day-by-day detail is kept for 90 days, then turned into monthly summaries.";
export const GARMIN_LOAD_FAILED = "Couldn't load Garmin status";
export const GARMIN_TURN_OFF_FAILED = "Couldn't turn off Garmin. Try again.";

export interface GarminView {
  headline: string;
  detail: string | null;
  /** A backfill is running: the pane shows a spinner and checks again. */
  busy: boolean;
  rows: { label: string; value: string }[];
}

const REJECTED_DETAIL =
  "Make a new key in Garmin Connect on the web (Settings, Personal API token) and add it on the Marlow server.";
const MISSING_DETAIL =
  "A Garmin Personal API key is added on the Marlow server. Marlow then checks Garmin every half hour during your day.";
const BACKFILLING_DETAIL = "Syncing older data…";
const UNAVAILABLE_DETAIL = "Couldn't reach Garmin at the last check. Marlow tries again within half an hour.";

export function garminView(s: GarminStatus, clock: GarminClock): GarminView {
  const rows: GarminView["rows"] = [];
  const checked = s.lastCheck === null ? null : agoLabel(s.lastCheck, clock.now);
  if (checked !== null) rows.push({ label: "Last checked", value: checked });
  const newest = s.newestActivity === null ? null : localDateLabel(s.newestActivity);
  if (newest !== null) rows.push({ label: "Newest activity", value: newest });
  rows.push(...storedRows(s.stored));

  let headline: string;
  let detail: string | null = null;
  switch (s.key) {
    case "rejected":
      headline = "Garmin no longer accepts the key";
      detail = REJECTED_DETAIL;
      break;
    case "missing":
      headline = "Not connected";
      detail = MISSING_DETAIL;
      break;
    case "unknown":
      headline = "Status unknown";
      break;
    case "ok":
      headline = "Connected";
      if (s.error === "rate_limited") {
        const until = s.pausedUntil === null ? null : resumeLabel(s.pausedUntil, clock);
        detail = until === null ? "Garmin asked Marlow to slow down." : `Garmin asked Marlow to slow down. Checking resumes at ${until}.`;
      } else if (s.error === "unavailable") {
        detail = UNAVAILABLE_DETAIL;
      } else if (s.backfilling) {
        // How long it has run, not how long is left: the number of activity
        // pages isn't known until the last one (Mike asked, 2026-12-20).
        const ago = s.backfillStarted === null ? null : agoLabel(s.backfillStarted, clock.now);
        detail = ago === null ? BACKFILLING_DETAIL : `Syncing older data, started ${ago}`;
      }
      break;
  }
  return { headline, detail, rows, busy: s.backfilling && s.key === "ok" && s.error === null };
}

/** Offered while a key is set (even a dead one) or anything is stored: the
 * delete clears both, so it has to be reachable whenever either exists. */
export function garminCanTurnOff(s: GarminStatus): boolean {
  const { days, activities, months } = s.stored;
  return s.key === "ok" || s.key === "rejected" || days > 0 || activities > 0 || months > 0;
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** One row per kind, each named for what it counts (Mike, 2026-12-20: "90
 * days (of what?)"): the days of daily detail, the workouts kept whole, and
 * the months older than that, kept as summaries. */
function storedRows(st: GarminStatus["stored"]): GarminView["rows"] {
  if (st.days === 0 && st.activities === 0 && st.months === 0) return [{ label: "Stored", value: "Nothing stored" }];
  const out = [
    { label: "Daily health", value: plural(st.days, "day", "days") },
    { label: "Recent workouts", value: String(st.activities) },
  ];
  if (st.months > 0) out.push({ label: "Monthly summaries", value: plural(st.months, "month", "months") });
  return out;
}

/** "12 min ago". Inside a minute, or in the future (clock skew between the
 * box and this device), "just now". null for a string that isn't a time. */
export function agoLabel(iso: string, now: number): string | null {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  const seconds = (now - t) / 1000;
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hr ago`;
  return `${plural(Math.floor(hours / 24), "day", "days")} ago`;
}

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "Thu 18 Dec" from a wall-clock string such as "2026-12-18T07:05:00". The
 * date is read as written: the server sent the user's own clock, so no zone
 * is applied (one would move the day for anyone far from UTC). */
export function localDateLabel(wallClock: string): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(wallClock);
  if (!m) return null;
  const [year, month, day] = [Number(m[1]), Number(m[2]), Number(m[3])];
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay();
  return `${WEEKDAYS[weekday]} ${day} ${MONTHS[month - 1]}`;
}

/** "5:30 PM" in the user's zone, with the weekday ("Sun 7:00 AM") when that
 * is not today there. */
function resumeLabel(iso: string, clock: GarminClock): string | null {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  const dayIn = (ms: number) =>
    new Intl.DateTimeFormat("en-CA", { timeZone: clock.timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(ms);
  // Newer ICU puts a narrow no-break space before AM/PM.
  const time = new Intl.DateTimeFormat("en-US", { timeZone: clock.timeZone, hour: "numeric", minute: "2-digit" })
    .format(t)
    .replace(/[\u202f\u00a0]/g, " ");
  if (dayIn(t) === dayIn(clock.now)) return time;
  const weekday = new Intl.DateTimeFormat("en-US", { timeZone: clock.timeZone, weekday: "short" }).format(t);
  return `${weekday} ${time}`;
}
