import { describe, expect, it } from "vitest"

import {
  AUTH_MESSAGES,
  GENERIC_ERROR_MESSAGE,
  NETWORK_ERROR_MESSAGE,
  WRONG_CREDENTIALS_MESSAGE,
  getAuthError,
  getAuthErrorMessage,
  isEmailAlreadyRegistered,
} from "@/lib/auth-errors"
import { formatLocalTime } from "@/lib/local-time"

import { httpError, networkError } from "./httpError"

const SENT = "2026-11-30T17:05:00Z"
const AVAILABLE = "2026-11-30T17:25:00Z"

describe("getAuthErrorMessage", () => {
  it("reports an unreachable server when there is no response", () => {
    expect(getAuthErrorMessage(networkError())).toBe(NETWORK_ERROR_MESSAGE)
  })

  it("reports wrong credentials on a 401", () => {
    expect(getAuthErrorMessage(httpError(401))).toBe(WRONG_CREDENTIALS_MESSAGE)
  })

  it("shows the backend detail on other statuses", () => {
    expect(getAuthErrorMessage(httpError(400, { detail: "Email already registered" }))).toBe(
      "Email already registered"
    )
  })

  it("falls back when detail is not a string", () => {
    expect(getAuthErrorMessage(httpError(422, { detail: [{ msg: "bad" }] }))).toBe(GENERIC_ERROR_MESSAGE)
  })

  it("falls back for an object detail with an unknown code", () => {
    expect(getAuthErrorMessage(httpError(400, { detail: { code: "SOMETHING_ELSE" } }))).toBe(
      GENERIC_ERROR_MESSAGE
    )
  })

  it("falls back for non-axios errors", () => {
    expect(getAuthErrorMessage(new Error("boom"))).toBe(GENERIC_ERROR_MESSAGE)
  })

  it("maps EMAIL_NOT_CONFIRMED with and without a last send", () => {
    const withSend = httpError(403, {
      detail: { code: "EMAIL_NOT_CONFIRMED", last_sent_at: SENT, resend_available_at: AVAILABLE },
    })
    expect(getAuthErrorMessage(withSend)).toBe(
      `Your email is not confirmed yet. We sent the last confirmation email at ${formatLocalTime(SENT)}.`
    )
    const noSend = httpError(403, {
      detail: { code: "EMAIL_NOT_CONFIRMED", last_sent_at: null, resend_available_at: null },
    })
    expect(getAuthErrorMessage(noSend)).toBe("Your email is not confirmed yet.")
  })

  it("maps RESEND_COOLDOWN with both times", () => {
    const error = httpError(429, {
      detail: { code: "RESEND_COOLDOWN", last_sent_at: SENT, resend_available_at: AVAILABLE },
    })
    expect(getAuthErrorMessage(error)).toBe(
      `We sent the last email at ${formatLocalTime(SENT)}. You can ask for a new one after ${formatLocalTime(AVAILABLE)}.`
    )
  })

  it("maps RESEND_DAILY_LIMIT, EMAIL_SEND_FAILED and TOKEN_INVALID", () => {
    expect(
      getAuthErrorMessage(httpError(429, { detail: { code: "RESEND_DAILY_LIMIT", resend_available_at: AVAILABLE } }))
    ).toBe(AUTH_MESSAGES.resendUserCap(AVAILABLE))
    expect(getAuthErrorMessage(httpError(503, { detail: { code: "EMAIL_SEND_FAILED" } }))).toBe(
      AUTH_MESSAGES.sendFailed
    )
    expect(getAuthErrorMessage(httpError(400, { detail: { code: "TOKEN_INVALID" } }))).toBe(
      AUTH_MESSAGES.invalidLinkNotice
    )
  })
})

describe("getAuthError", () => {
  it("returns the code and times", () => {
    const error = httpError(403, {
      detail: { code: "EMAIL_NOT_CONFIRMED", last_sent_at: SENT, resend_available_at: AVAILABLE },
    })
    expect(getAuthError(error)).toEqual({
      code: "EMAIL_NOT_CONFIRMED",
      lastSentAt: SENT,
      resendAvailableAt: AVAILABLE,
    })
  })

  it("returns null for string details and non-axios errors", () => {
    expect(getAuthError(httpError(400, { detail: "Email already registered" }))).toBeNull()
    expect(getAuthError(new Error("boom"))).toBeNull()
  })
})

describe("isEmailAlreadyRegistered", () => {
  it("matches only the register 400", () => {
    expect(isEmailAlreadyRegistered(httpError(400, { detail: "Email already registered" }))).toBe(true)
    expect(isEmailAlreadyRegistered(httpError(400, { detail: "Something else" }))).toBe(false)
    expect(isEmailAlreadyRegistered(httpError(401, { detail: "Email already registered" }))).toBe(false)
  })
})
