import { describe, expect, it } from "vitest"

import { formatLocalTime } from "@/lib/local-time"

const NOW = new Date("2026-11-30T18:00:00Z")

describe("formatLocalTime", () => {
  it("shows hours and minutes in 24-hour time for the same local day", () => {
    expect(formatLocalTime("2026-11-30T17:05:00Z", { now: NOW, timeZone: "America/Sao_Paulo" })).toBe("14:05")
    expect(formatLocalTime("2026-11-30T17:05:00Z", { now: NOW, timeZone: "UTC" })).toBe("17:05")
  })

  it("adds the date when the local day differs", () => {
    expect(formatLocalTime("2026-12-01T02:30:00Z", { now: NOW, timeZone: "UTC" })).toBe("Dec 1, 02:30")
  })

  it("compares days in the given time zone", () => {
    // 02:30 UTC on Dec 1 is still Nov 30 in São Paulo.
    expect(formatLocalTime("2026-12-01T02:30:00Z", { now: NOW, timeZone: "America/Sao_Paulo" })).toBe("23:30")
  })
})
