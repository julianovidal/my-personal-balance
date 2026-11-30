import { act, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useEffect } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { api } from "@/api/client"
import { AuthProvider, useAuth } from "@/contexts/AuthContext"

import { stubAdapter } from "./stubAdapter"

const USER = { id: 1, name: "Ana Souza", email: "ana@example.com" }

const captured: { auth: ReturnType<typeof useAuth> | null } = { auth: null }

function Probe() {
  const value = useAuth()
  // Captured in an effect so tests can call register, resendConfirmation and confirmEmail directly.
  useEffect(() => {
    captured.auth = value
  })
  const { loading, user, logout } = value
  return (
    <>
      <p>{loading ? "loading" : (user?.name ?? "no user")}</p>
      <button onClick={logout}>log out</button>
    </>
  )
}

function renderAuth() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>
  )
  return queryClient
}

const originalAdapter = api.defaults.adapter

describe("AuthProvider", () => {
  beforeEach(() => localStorage.clear())
  afterEach(() => {
    api.defaults.adapter = originalAdapter
    localStorage.clear()
  })

  it("logout removes the token, clears the user and empties the query cache", async () => {
    localStorage.setItem("token", "t1")
    api.defaults.adapter = stubAdapter({ "/profile": { status: 200, data: USER } })
    const queryClient = renderAuth()
    expect(await screen.findByText("Ana Souza")).toBeInTheDocument()
    queryClient.setQueryData(["accounts"], [{ id: 1 }])

    await userEvent.click(screen.getByRole("button", { name: "log out" }))

    expect(screen.getByText("no user")).toBeInTheDocument()
    expect(localStorage.getItem("token")).toBeNull()
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
  })

  it("a 401 from a later request logs the user out", async () => {
    localStorage.setItem("token", "t1")
    api.defaults.adapter = stubAdapter({
      "/profile": { status: 200, data: USER },
      "/accounts": { status: 401 },
    })
    renderAuth()
    expect(await screen.findByText("Ana Souza")).toBeInTheDocument()

    await act(() => api.get("/accounts").catch(() => undefined))

    expect(screen.getByText("no user")).toBeInTheDocument()
    expect(localStorage.getItem("token")).toBeNull()
  })

  it("a stored token rejected by /profile ends with no user and no token", async () => {
    localStorage.setItem("token", "expired")
    api.defaults.adapter = stubAdapter({ "/profile": { status: 401 } })
    renderAuth()

    await waitFor(() => expect(screen.getByText("no user")).toBeInTheDocument())
    expect(localStorage.getItem("token")).toBeNull()
  })

  it("with no stored token it is not loading and has no user", () => {
    renderAuth()
    expect(screen.getByText("no user")).toBeInTheDocument()
  })

  it("register does not log in for a PENDING response", async () => {
    const pending = { ...USER, status: "PENDING", email_sent: true }
    const calls: string[] = []
    const routes = stubAdapter({ "/auth/register": { status: 201, data: pending } })
    api.defaults.adapter = (config) => {
      calls.push(config.url ?? "")
      return routes(config)
    }
    renderAuth()

    const result = await act(() => captured.auth!.register("Ana Souza", "ana@example.com", "secret"))

    expect(result).toEqual(pending)
    expect(calls).toEqual(["/auth/register"])
    expect(screen.getByText("no user")).toBeInTheDocument()
  })

  it("register logs in for a response with no status", async () => {
    api.defaults.adapter = stubAdapter({
      "/auth/register": { status: 200, data: USER },
      "/auth/login": { status: 200, data: { access_token: "t2" } },
      "/profile": { status: 200, data: USER },
    })
    renderAuth()

    await act(() => captured.auth!.register("Ana Souza", "ana@example.com", "secret"))

    expect(await screen.findByText("Ana Souza")).toBeInTheDocument()
    expect(localStorage.getItem("token")).toBe("t2")
  })

  it("resendConfirmation and confirmEmail return the response", async () => {
    api.defaults.adapter = stubAdapter({
      "/auth/resend-confirmation": { status: 200, data: { status: "sent", last_sent_at: "2026-11-30T17:05:00Z" } },
      "/auth/confirm-email": { status: 200, data: { status: "confirmed" } },
    })
    renderAuth()

    await expect(captured.auth!.resendConfirmation("ana@example.com", "secret")).resolves.toEqual({
      status: "sent",
      last_sent_at: "2026-11-30T17:05:00Z",
    })
    await expect(captured.auth!.confirmEmail("abc")).resolves.toBe("confirmed")
  })
})
