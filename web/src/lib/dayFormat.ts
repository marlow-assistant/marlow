// Wording for "Your day" (Settings). The box sends facts (a code, "HH:MM");
// what to say about them is the client's job (server/preferences.py).

/** What `GET`/`POST /v1/preferences` carry for the day. 24h "HH:MM". */
export interface DayTimes {
  dayStart: string;
  dayEnd: string;
  /** Hours between check-ins, 0 = off. Null from a box that predates it. */
  checkinEveryHours: number | null;
  /** "Repeat reminders daily" for to-do reminders. Null from a box that
   * predates it. */
  renudge: boolean | null;
  /** The later start on weekends and holidays (docs/tasks/later-start.md):
   * "HH:MM" or "off". Null from a box that predates it, as the next two. */
  lateStart: string | null;
  /** "CA-AB", or "none" for weekends only. */
  holidayRegion: string | null;
  optionalHolidays: boolean | null;
}

/** `GET /v1/holidays`: the regions on offer, and what optional adds in each. */
export interface HolidayCountry {
  code: string;
  name: string;
  aboutUrl: string;
  regions: { code: string; name: string; optional: string[] }[];
}

export const LATE_START_DEFAULT = "09:00";
export const LATE_START_FOOTER =
  "On these days, Marlow's morning jobs, like your briefing, wait until the time you choose. Reminders still arrive on time.";
export const HOLIDAYS_LOAD_FAILED = "Couldn't load the list of holidays.";

/** The row's value: "Off", or the time in the reader's own style. */
export function lateStartSummary(lateStart: string, locale?: string): string {
  if (!isClockTime(lateStart)) return "Off";
  const [h, m] = lateStart.split(":").map(Number);
  // A fixed mid-January day: only the time of day is meant.
  return new Date(2001, 0, 15, h, m).toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit" });
}

const HINT_NAMES = 6;

function nameList(names: string[]): string {
  const shown = names.length > HINT_NAMES ? names.slice(0, HINT_NAMES - 1) : names;
  const last = names.length > shown.length ? `${names.length - shown.length} more` : null;
  const all = last ? [...shown, last] : shown;
  return all.length < 2 ? all.join("") : `${all.slice(0, -1).join(", ")} and ${all[all.length - 1]}`;
}

/** What the chosen region means, in the words under the switch. The names are
 * the box's (server/days_off.py), so the hint can't promise a day it doesn't
 * act on. */
export function holidayHint(
  countries: HolidayCountry[],
  region: string,
): { text: string; hasOptional: boolean; link: { label: string; url: string } | null } {
  const country = countries.find((c) => c.regions.some((r) => r.code === region));
  const found = country?.regions.find((r) => r.code === region);
  if (!country || !found) {
    return {
      text: "Choose where you live to include holidays. Until then, only weekends count.",
      hasOptional: false,
      link: null,
    };
  }
  const the = country.code === "CA" ? "Canada" : `the ${country.name}`;
  return {
    text: found.optional.length
      ? `Optional holidays in ${found.name}: ${nameList(found.optional)}. Many people work these days, so they only count if you include them.`
      : `${found.name} has bank holidays only, no optional ones.`,
    hasOptional: found.optional.length > 0,
    link: country.aboutUrl ? { label: `Read about holidays in ${the}`, url: country.aboutUrl } : null,
  };
}

/** 0 (off) through 6, the range the box accepts. */
export const CHECKIN_HOURS = [0, 1, 2, 3, 4, 5, 6] as const;

export function checkinLabel(hours: number): string {
  if (hours === 0) return "Off";
  return hours === 1 ? "Every hour" : `Every ${hours} hours`;
}

export const DAY_SAVE_FAILED = "Couldn't save that time.";
/** The check-in refusal is FastAPI's own validation, whose `detail` is not a
 * code, so there is nothing to map: any refusal reads the same. */
export const CHECKIN_SAVE_FAILED = "Couldn't save that setting.";
export const DAY_OFFLINE = "Couldn't save. Check your connection.";

/** The 422 `detail` code → one line. Anything unrecognised reads as the
 * generic failure, so a code a newer box adds never shows as a raw string. */
export function dayErrorMessage(code: string | null): string {
  switch (code) {
    case "day_start_range":
      return "Your day has to start between 4 and noon.";
    case "day_end_range":
      return "Your day has to end between 8 pm and 3 am.";
    case "late_start_range":
      return "Choose a time between 5 am and 2 pm.";
    case "night_too_short":
      return "Leave at least 4 hours between the end of your day and the next start.";
    default:
      return DAY_SAVE_FAILED;
  }
}

/** A zero-padded 24h "HH:MM", the one shape the box takes and the time input
 * produces. An input being cleared yields "", which is not a time to send. */
export function isClockTime(s: string): boolean {
  return /^([01]\d|2[0-3]):[0-5]\d$/.test(s);
}
