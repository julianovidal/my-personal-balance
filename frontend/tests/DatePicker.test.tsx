import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it, vi } from "vitest"

import { DatePicker } from "@/components/date-picker"

function Harness(props: { initial: string; min?: string; max?: string; onChange?: (v: string) => void }) {
  const [value, setValue] = useState(props.initial)
  return (
    <>
      <label htmlFor="d">Date</label>
      <DatePicker
        id="d"
        value={value}
        min={props.min}
        max={props.max}
        onChange={(v) => {
          setValue(v)
          props.onChange?.(v)
        }}
      />
    </>
  )
}

const day = (name: RegExp) => screen.findByRole("button", { name })

describe("DatePicker", () => {
  it("shows the formatted value, or a placeholder when empty", () => {
    const { unmount } = render(<Harness initial="2026-03-10" />)
    expect(screen.getByLabelText("Date")).toHaveTextContent("Mar 10, 2026")
    unmount()
    render(<Harness initial="" />)
    expect(screen.getByLabelText("Date")).toHaveTextContent("Pick a date")
  })

  it("emits a local YYYY-MM-DD string and closes after picking a day", async () => {
    const onChange = vi.fn()
    render(<Harness initial="2026-03-10" onChange={onChange} />)

    await userEvent.click(screen.getByLabelText("Date"))
    await userEvent.click(await day(/March 15th, 2026/))

    expect(onChange).toHaveBeenCalledWith("2026-03-15")
    expect(screen.getByLabelText("Date")).toHaveTextContent("Mar 15, 2026")
    await waitFor(() => expect(screen.queryByRole("grid")).not.toBeInTheDocument())
  })

  it("disables days outside min and max", async () => {
    render(<Harness initial="2026-03-10" min="2026-03-05" max="2026-03-20" />)
    await userEvent.click(screen.getByLabelText("Date"))

    expect(await day(/March 4th, 2026/)).toBeDisabled()
    expect(await day(/March 21st, 2026/)).toBeDisabled()
    expect(await day(/March 5th, 2026/)).toBeEnabled()
    expect(await day(/March 20th, 2026/)).toBeEnabled()
  })

  it("keeps the value when the selected day is clicked again", async () => {
    const onChange = vi.fn()
    render(<Harness initial="2026-03-10" onChange={onChange} />)
    await userEvent.click(screen.getByLabelText("Date"))
    await userEvent.click(await day(/March 10th, 2026/))

    expect(onChange).not.toHaveBeenCalledWith("")
    expect(screen.getByLabelText("Date")).toHaveTextContent("Mar 10, 2026")
  })
})
