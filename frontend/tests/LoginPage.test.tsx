import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { Route, Routes } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { AUTH_MESSAGES } from "@/lib/auth-errors"
import { formatLocalTime } from "@/lib/local-time"
import { LoginPage } from "@/pages/LoginPage"

import { httpError, networkError } from "./httpError"
import { renderWithProviders } from "./render"

const authState = vi.hoisted(() => ({
  user: null as null | { id: number; name: string; email: string },
  login: vi.fn(),
  register: vi.fn(),
  resendConfirmation: vi.fn(),
  confirmEmail: vi.fn(),
}))

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    user: authState.user,
    loading: false,
    login: authState.login,
    register: authState.register,
    resendConfirmation: authState.resendConfirmation,
    confirmEmail: authState.confirmEmail,
    logout: vi.fn(),
  }),
}))

const SENT = "2026-11-30T17:05:00Z"
const AVAILABLE = "2026-11-30T17:25:00Z"
const NOT_CONFIRMED = httpError(403, {
  detail: { code: "EMAIL_NOT_CONFIRMED", last_sent_at: SENT, resend_available_at: AVAILABLE },
})

function renderLogin(state?: unknown) {
  return renderWithProviders(
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<p>home</p>} />
    </Routes>,
    { route: "/login", state }
  )
}

async function fillLogin() {
  await userEvent.type(screen.getByLabelText("Email"), "ana@example.com")
  await userEvent.type(screen.getByLabelText("Password"), "secret")
}

async function submitRegister() {
  await userEvent.click(screen.getByRole("button", { name: "Need an account? Register" }))
  await userEvent.type(screen.getByLabelText("Name"), "Ana Souza")
  await fillLogin()
  await userEvent.click(screen.getByRole("button", { name: "Create account" }))
}

async function reachNotConfirmed() {
  authState.login.mockRejectedValueOnce(NOT_CONFIRMED)
  renderLogin()
  await fillLogin()
  await userEvent.click(screen.getByRole("button", { name: "Log in" }))
  await screen.findByRole("button", { name: AUTH_MESSAGES.resendButton })
}

describe("LoginPage", () => {
  beforeEach(() => {
    authState.user = null
    authState.login.mockReset().mockResolvedValue(undefined)
    // No status: what an older backend returns, and register logs in for it.
    authState.register.mockReset().mockResolvedValue({ id: 1, name: "Ana Souza", email: "ana@example.com" })
    authState.resendConfirmation.mockReset()
    authState.confirmEmail.mockReset()
  })

  it("shows email, password and Log in, without a name field", () => {
    renderLogin()
    expect(screen.getByLabelText("Email")).toBeInTheDocument()
    expect(screen.getByLabelText("Password")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument()
    expect(screen.queryByLabelText("Name")).not.toBeInTheDocument()
  })

  it("logs in and goes to the dashboard", async () => {
    renderLogin()
    await fillLogin()
    await userEvent.click(screen.getByRole("button", { name: "Log in" }))
    expect(authState.login).toHaveBeenCalledWith("ana@example.com", "secret")
    expect(await screen.findByText("home")).toBeInTheDocument()
  })

  it("shows wrong credentials on a 401 and stays on the page", async () => {
    authState.login.mockRejectedValue(httpError(401))
    renderLogin()
    await fillLogin()
    await userEvent.click(screen.getByRole("button", { name: "Log in" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password.")
    expect(screen.queryByText("home")).not.toBeInTheDocument()
  })

  it("shows an unreachable-server message on a network error", async () => {
    authState.login.mockRejectedValue(networkError())
    renderLogin()
    await fillLogin()
    await userEvent.click(screen.getByRole("button", { name: "Log in" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the server. Check that the backend is running."
    )
  })

  it("toggles to register and back", async () => {
    renderLogin()
    await userEvent.click(screen.getByRole("button", { name: "Need an account? Register" }))
    expect(screen.getByLabelText("Name")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Create account" })).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Already have an account? Log in" }))
    expect(screen.queryByLabelText("Name")).not.toBeInTheDocument()
  })

  it("a pending registration shows the check-inbox text and stays on the page", async () => {
    authState.register.mockResolvedValue({
      id: 1,
      name: "Ana Souza",
      email: "ana@example.com",
      status: "PENDING",
      email_sent: true,
    })
    renderLogin()
    await submitRegister()
    expect(authState.register).toHaveBeenCalledWith("Ana Souza", "ana@example.com", "secret")
    expect(await screen.findByRole("status")).toHaveTextContent(AUTH_MESSAGES.checkInbox("ana@example.com"))
    expect(screen.queryByText("home")).not.toBeInTheDocument()
  })

  it("a pending registration whose email failed says so", async () => {
    authState.register.mockResolvedValue({
      id: 1,
      name: "Ana Souza",
      email: "ana@example.com",
      status: "PENDING",
      email_sent: false,
    })
    renderLogin()
    await submitRegister()
    expect(await screen.findByRole("status")).toHaveTextContent(AUTH_MESSAGES.emailNotSent)
  })

  it("a register response with no status goes to the dashboard", async () => {
    renderLogin()
    await submitRegister()
    expect(await screen.findByText("home")).toBeInTheDocument()
  })

  it("adds the confirmation hint to a duplicate email", async () => {
    authState.register.mockRejectedValue(httpError(400, { detail: "Email already registered" }))
    renderLogin()
    await submitRegister()
    expect(await screen.findByRole("alert")).toHaveTextContent(AUTH_MESSAGES.duplicateEmail)
  })

  it("a 403 not-confirmed shows the last send time and the resend button", async () => {
    await reachNotConfirmed()
    expect(screen.getByText(AUTH_MESSAGES.notConfirmed(SENT))).toBeInTheDocument()
    expect(screen.queryByText("home")).not.toBeInTheDocument()
  })

  it("resend success shows when the email was sent", async () => {
    const sentAt = "2026-11-30T17:30:00Z"
    authState.resendConfirmation.mockResolvedValue({ status: "sent", last_sent_at: sentAt })
    await reachNotConfirmed()
    await userEvent.click(screen.getByRole("button", { name: AUTH_MESSAGES.resendButton }))
    expect(authState.resendConfirmation).toHaveBeenCalledWith("ana@example.com", "secret")
    expect(await screen.findByRole("status")).toHaveTextContent(AUTH_MESSAGES.resendSent(sentAt))
  })

  it("resend inside the cooldown shows both times", async () => {
    authState.resendConfirmation.mockRejectedValue(
      httpError(429, { detail: { code: "RESEND_COOLDOWN", last_sent_at: SENT, resend_available_at: AVAILABLE } })
    )
    await reachNotConfirmed()
    await userEvent.click(screen.getByRole("button", { name: AUTH_MESSAGES.resendButton }))
    const status = await screen.findByRole("status")
    expect(status).toHaveTextContent(AUTH_MESSAGES.resendCooldown(SENT, AVAILABLE))
    expect(status).toHaveTextContent(formatLocalTime(SENT))
    expect(status).toHaveTextContent(formatLocalTime(AVAILABLE))
  })

  it("resend at the user cap and on a send failure show their text", async () => {
    authState.resendConfirmation
      .mockRejectedValueOnce(httpError(429, { detail: { code: "RESEND_DAILY_LIMIT", resend_available_at: AVAILABLE } }))
      .mockRejectedValueOnce(httpError(503, { detail: { code: "EMAIL_SEND_FAILED" } }))
    await reachNotConfirmed()
    const button = screen.getByRole("button", { name: AUTH_MESSAGES.resendButton })

    await userEvent.click(button)
    expect(await screen.findByText(AUTH_MESSAGES.resendUserCap(AVAILABLE))).toBeInTheDocument()

    await userEvent.click(button)
    expect(await screen.findByText(AUTH_MESSAGES.sendFailed)).toBeInTheDocument()
  })

  it("resend for an already confirmed user logs in and goes to the dashboard", async () => {
    authState.resendConfirmation.mockResolvedValue({ status: "already_confirmed", last_sent_at: null })
    await reachNotConfirmed()
    await userEvent.click(screen.getByRole("button", { name: AUTH_MESSAGES.resendButton }))
    expect(await screen.findByText("home")).toBeInTheDocument()
    expect(authState.login).toHaveBeenLastCalledWith("ana@example.com", "secret")
  })

  it("back to log in returns from the not-confirmed view", async () => {
    await reachNotConfirmed()
    await userEvent.click(screen.getByRole("button", { name: AUTH_MESSAGES.backToLogin }))
    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument()
  })

  it("back to log in returns from the check-inbox view", async () => {
    authState.register.mockResolvedValue({ id: 1, name: "A", email: "a@b.co", status: "PENDING", email_sent: true })
    renderLogin()
    await submitRegister()
    await screen.findByRole("status")
    await userEvent.click(screen.getByRole("button", { name: AUTH_MESSAGES.backToLogin }))
    expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument()
  })

  it("shows the confirmed notice from the confirm page", () => {
    renderLogin({ notice: "confirmed" })
    expect(screen.getByRole("status")).toHaveTextContent(AUTH_MESSAGES.confirmedNotice)
  })

  it("shows the invalid-link notice from the confirm page", () => {
    renderLogin({ notice: "invalidLink" })
    expect(screen.getByRole("status")).toHaveTextContent(AUTH_MESSAGES.invalidLinkNotice)
  })

  it("disables the submit button while the request runs", async () => {
    let resolve!: () => void
    authState.login.mockReturnValue(new Promise<void>((r) => (resolve = r)))
    renderLogin()
    await fillLogin()
    await userEvent.click(screen.getByRole("button", { name: "Log in" }))
    expect(screen.getByRole("button", { name: "Log in" })).toBeDisabled()
    resolve()
    expect(await screen.findByText("home")).toBeInTheDocument()
  })

  it("redirects a logged-in user to the dashboard", () => {
    authState.user = { id: 1, name: "Ana Souza", email: "ana@example.com" }
    renderLogin()
    expect(screen.getByText("home")).toBeInTheDocument()
  })
})
