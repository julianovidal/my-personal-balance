type FormatOptions = {
  /** Compared against to decide whether to show the date. Defaults to now. */
  now?: Date
  /** IANA time zone. Undefined means the browser's zone; tests pass it explicitly. */
  timeZone?: string
}

function dayKey(date: Date, timeZone: string | undefined) {
  return new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone,
  }).format(date)
}

/**
 * Formats an ISO UTC time in the browser's time zone: `14:05`, or `Dec 1, 14:05`
 * when the local day differs from `now`'s. Pinned to en-US like the other formatters.
 */
export function formatLocalTime(isoUtc: string, { now = new Date(), timeZone }: FormatOptions = {}) {
  const date = new Date(isoUtc)
  const time = new Intl.DateTimeFormat("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).format(date)
  if (dayKey(date, timeZone) === dayKey(now, timeZone)) return time
  const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone }).format(date)
  return `${day}, ${time}`
}
