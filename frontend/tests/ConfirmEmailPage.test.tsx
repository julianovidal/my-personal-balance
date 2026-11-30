import { StrictMode } from "react"
import { screen } from "@testing-library/react"
import { Route, Routes, useLocation } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { GENERIC_ERROR_MESSAGE, NETWORK_ERROR_MESSAGE } from "@/lib/auth-errors"
import { ConfirmEmailPage } from "@/pages/ConfirmEmailPage"

import { httpError, networkError } from "./httpError"
import { renderWithProviders } from "./render"

const authState = vi.hoisted(() => ({ confirmEmail: vi.fn() }))

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ confirmEmail: authState.confirmEmail }),
}))

function LoginProbe() {
  const location = useLocation()
  const notice = (location.state as { notice?: string } | null)?.notice ?? "none"
  return <p>login notice: {notice}</p>
}

function renderConfirm(route: string) {
  return renderWithProviders(
    <StrictMode>
      <Routes>
        <Route path="/confirm-email" element={<ConfirmEmailPage />} />
        <Route path="/login" element={<LoginProbe />} />
      </Routes>
    </StrictMode>,
    { route }
  )
}

describe("ConfirmEmailPage", () => {
  beforeEach(() => {
    authState.confirmEmail.mockReset()
  })

  it("posts the token exactly once and goes to login with the confirmed notice", async () => {
    authState.confirmEmail.mockResolvedValue("confirmed")
    renderConfirm("/confirm-email#token=abc")
    expect(await screen.findByText("login notice: confirmed")).toBeInTheDocument()
    expect(authState.confirmEmail).toHaveBeenCalledTimes(1)
    expect(authState.confirmEmail).toHaveBeenCalledWith("abc")
  })

  it("treats already_confirmed as confirmed", async () => {
    authState.confirmEmail.mockResolvedValue("already_confirmed")
    renderConfirm("/confirm-email#token=abc")
    expect(await screen.findByText("login notice: confirmed")).toBeInTheDocument()
  })

  it("a 400 goes to login with the invalid-link notice", async () => {
    authState.confirmEmail.mockRejectedValue(httpError(400, { detail: { code: "TOKEN_INVALID" } }))
    renderConfirm("/confirm-email#token=abc")
    expect(await screen.findByText("login notice: invalidLink")).toBeInTheDocument()
  })

  it("no token or an empty token goes to login without posting", async () => {
    renderConfirm("/confirm-email")
    expect(await screen.findByText("login notice: invalidLink")).toBeInTheDocument()
    expect(authState.confirmEmail).not.toHaveBeenCalled()
  })

  it("an empty #token= counts as no token", async () => {
    renderConfirm("/confirm-email#token=")
    expect(await screen.findByText("login notice: invalidLink")).toBeInTheDocument()
    expect(authState.confirmEmail).not.toHaveBeenCalled()
  })

  it("a 500 shows the generic error with a link to log in", async () => {
    authState.confirmEmail.mockRejectedValue(httpError(500))
    renderConfirm("/confirm-email#token=abc")
    expect(await screen.findByRole("alert")).toHaveTextContent(GENERIC_ERROR_MESSAGE)
    expect(screen.getByRole("link", { name: "Go to log in" })).toHaveAttribute("href", "/login")
  })

  it("a network error shows the unreachable-server message", async () => {
    authState.confirmEmail.mockRejectedValue(networkError())
    renderConfirm("/confirm-email#token=abc")
    expect(await screen.findByRole("alert")).toHaveTextContent(NETWORK_ERROR_MESSAGE)
  })
})
