import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ProfilePage } from "@/pages/ProfilePage"

import { renderWithProviders } from "./render"

const api = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock("@/api/client", () => ({ api }))

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: 1, name: "Ana Souza", email: "ana@example.com" } }),
}))

describe("ProfilePage", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
  })

  it("shows the user's name, email and initials", () => {
    renderWithProviders(<ProfilePage />)
    expect(screen.getByText("Ana Souza")).toBeInTheDocument()
    expect(screen.getByText("ana@example.com")).toBeInTheDocument()
    expect(screen.getByText("AS")).toBeInTheDocument()
  })

  it("does not manage tags", () => {
    renderWithProviders(<ProfilePage />)
    expect(screen.queryByText("Tags")).not.toBeInTheDocument()
    expect(screen.queryByLabelText("New tag label")).not.toBeInTheDocument()
    expect(api.get).not.toHaveBeenCalled()
  })

  it("switches the theme and stores the choice", async () => {
    renderWithProviders(<ProfilePage />)
    await userEvent.click(screen.getByRole("button", { name: "Dark" }))
    expect(document.documentElement).toHaveClass("dark")
    expect(localStorage.getItem("theme")).toBe("dark")
  })
})
