import { isAxiosError } from "axios"

import { formatLocalTime } from "@/lib/local-time"

export const NETWORK_ERROR_MESSAGE = "Can't reach the server. Check that the backend is running."
export const WRONG_CREDENTIALS_MESSAGE = "Wrong email or password."
export const GENERIC_ERROR_MESSAGE = "Something went wrong. Try again."
export const EMAIL_ALREADY_REGISTERED = "Email already registered"

/** Every user-facing string of the email confirmation flow. Times are ISO UTC strings from the API. */
export const AUTH_MESSAGES = {
  checkInbox: (email: string) => `Check your inbox at ${email}. The link expires in 24 hours.`,
  emailNotSent:
    "Your account was created, but we couldn't send the confirmation email. Log in in a few minutes to get one.",
  notConfirmed: (lastSentAt: string | null) =>
    lastSentAt
      ? `Your email is not confirmed yet. We sent the last confirmation email at ${formatLocalTime(lastSentAt)}.`
      : "Your email is not confirmed yet.",
  resendSent: (lastSentAt: string) =>
    `We sent a new confirmation email at ${formatLocalTime(lastSentAt)}. Check your inbox.`,
  resendCooldown: (lastSentAt: string, availableAt: string) =>
    `We sent the last email at ${formatLocalTime(lastSentAt)}. You can ask for a new one after ${formatLocalTime(availableAt)}.`,
  resendUserCap: (availableAt: string) =>
    `You've asked for too many emails. Try again after ${formatLocalTime(availableAt)}.`,
  sendFailed: "We couldn't send the email right now. Try again in a few minutes.",
  confirmedNotice: "Your email is confirmed. Log in to continue.",
  invalidLinkNotice: "This confirmation link is invalid or has expired. Log in to get a new one.",
  duplicateEmail: "Email already registered. If you haven't confirmed it yet, log in to get a new link.",
  resendButton: "Send a new confirmation email",
  backToLogin: "Back to log in",
} as const

export type AuthErrorCode =
  | "EMAIL_NOT_CONFIRMED"
  | "RESEND_COOLDOWN"
  | "RESEND_DAILY_LIMIT"
  | "EMAIL_SEND_FAILED"
  | "TOKEN_INVALID"

const AUTH_ERROR_CODES: readonly string[] = [
  "EMAIL_NOT_CONFIRMED",
  "RESEND_COOLDOWN",
  "RESEND_DAILY_LIMIT",
  "EMAIL_SEND_FAILED",
  "TOKEN_INVALID",
]

export type AuthError = {
  code: AuthErrorCode
  lastSentAt: string | null
  resendAvailableAt: string | null
}

function detailOf(error: unknown): unknown {
  if (!isAxiosError(error) || !error.response) return undefined
  return (error.response.data as { detail?: unknown } | undefined)?.detail
}

/** The structured error of the email confirmation endpoints, or null. */
export function getAuthError(error: unknown): AuthError | null {
  const detail = detailOf(error)
  if (!detail || typeof detail !== "object") return null
  const { code, last_sent_at, resend_available_at } = detail as Record<string, unknown>
  if (typeof code !== "string" || !AUTH_ERROR_CODES.includes(code)) return null
  return {
    code: code as AuthErrorCode,
    lastSentAt: typeof last_sent_at === "string" ? last_sent_at : null,
    resendAvailableAt: typeof resend_available_at === "string" ? resend_available_at : null,
  }
}

function messageForCode({ code, lastSentAt, resendAvailableAt }: AuthError): string {
  switch (code) {
    case "EMAIL_NOT_CONFIRMED":
      return AUTH_MESSAGES.notConfirmed(lastSentAt)
    case "RESEND_COOLDOWN":
      return lastSentAt && resendAvailableAt
        ? AUTH_MESSAGES.resendCooldown(lastSentAt, resendAvailableAt)
        : AUTH_MESSAGES.sendFailed
    case "RESEND_DAILY_LIMIT":
      return resendAvailableAt ? AUTH_MESSAGES.resendUserCap(resendAvailableAt) : AUTH_MESSAGES.sendFailed
    case "EMAIL_SEND_FAILED":
      return AUTH_MESSAGES.sendFailed
    case "TOKEN_INVALID":
      return AUTH_MESSAGES.invalidLinkNotice
  }
}

export function getAuthErrorMessage(error: unknown): string {
  if (!isAxiosError(error)) return GENERIC_ERROR_MESSAGE
  // No response means the request never got an answer: server down or blocked by CORS.
  if (!error.response) return NETWORK_ERROR_MESSAGE
  if (error.response.status === 401) return WRONG_CREDENTIALS_MESSAGE
  const authError = getAuthError(error)
  if (authError) return messageForCode(authError)
  const detail = detailOf(error)
  return typeof detail === "string" ? detail : GENERIC_ERROR_MESSAGE
}

/** True for the register 400 that means the address is taken. */
export function isEmailAlreadyRegistered(error: unknown): boolean {
  return isAxiosError(error) && error.response?.status === 400 && detailOf(error) === EMAIL_ALREADY_REGISTERED
}

/** For non-auth requests: a 401 here is handled by the session, so only detail matters. */
export function getApiErrorMessage(error: unknown): string {
  if (!isAxiosError(error)) return GENERIC_ERROR_MESSAGE
  if (!error.response) return NETWORK_ERROR_MESSAGE
  const detail = (error.response.data as { detail?: unknown } | undefined)?.detail
  return typeof detail === "string" ? detail : GENERIC_ERROR_MESSAGE
}
