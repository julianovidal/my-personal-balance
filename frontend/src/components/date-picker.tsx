import { CalendarIcon } from "lucide-react"
import * as React from "react"

import { Button } from "@/components/ui/button"
import { Calendar } from "@/components/ui/calendar"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { cn } from "@/lib/utils"
import { formatDate, fromDateInput, toDateInput } from "@/pages/transactions/dates"

type Props = {
  id?: string
  /** "YYYY-MM-DD" in local time, or "" when unset. */
  value: string
  onChange: (value: string) => void
  /** Earliest selectable day, "YYYY-MM-DD". */
  min?: string
  /** Latest selectable day, "YYYY-MM-DD". */
  max?: string
  placeholder?: string
  className?: string
  "aria-invalid"?: boolean
}

const THIS_YEAR = new Date().getFullYear()
const START_MONTH = new Date(THIS_YEAR - 30, 0, 1)
const END_MONTH = new Date(THIS_YEAR + 5, 11, 31)

/** A shadcn date picker that reads and writes "YYYY-MM-DD" strings like `<input type="date">`. */
export function DatePicker({
  id,
  value,
  onChange,
  min,
  max,
  placeholder = "Pick a date",
  className,
  "aria-invalid": ariaInvalid,
}: Props) {
  const [open, setOpen] = React.useState(false)
  const selected = value ? fromDateInput(value) : undefined

  const disabled = [
    ...(min ? [{ before: fromDateInput(min) }] : []),
    ...(max ? [{ after: fromDateInput(max) }] : []),
  ]

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        render={
          <Button
            id={id}
            type="button"
            variant="outline"
            aria-invalid={ariaInvalid || undefined}
            className={cn(
              "w-full justify-start font-normal",
              !value && "text-muted-foreground",
              className,
            )}
          />
        }
      >
        <CalendarIcon />
        {value ? formatDate(value) : placeholder}
      </PopoverTrigger>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="single"
          required
          selected={selected}
          defaultMonth={selected}
          captionLayout="dropdown"
          startMonth={START_MONTH}
          endMonth={END_MONTH}
          disabled={disabled}
          onSelect={(date) => {
            onChange(toDateInput(date))
            setOpen(false)
          }}
        />
      </PopoverContent>
    </Popover>
  )
}
