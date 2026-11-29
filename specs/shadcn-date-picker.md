# Spec: Pick dates with the shadcn date picker

## Objective

The Transactions page uses the browser's native `<input type="date">` in three places: the From and To filters, and the Date field of the add/edit transaction dialog. The native control looks different in every browser, ignores the app theme, and does not match the other shadcn controls.

Replace all three with the shadcn date picker: an outline button that shows the formatted date (`Mar 10, 2026`) and opens a popover with the shadcn `Calendar`.

Behavior to keep:

- Values stay `YYYY-MM-DD` strings in local time (`frontend/src/pages/transactions/dates.ts`). No `toISOString()`.
- From cannot go past To, and To cannot go before From. Days outside the range are disabled in the calendar.
- Picking a From or To date switches the period preset to Custom, as typing a date did.
- A filter date cannot be cleared. Clicking the selected day again keeps the current value.
- The transaction dialog still shows "Pick a date." when the date is empty on submit.
- Each field keeps its label (`filter-from`, `filter-to`, `tx-date`), so the trigger is found by its label.

Picking a day closes the popover. The calendar opens on the month of the current value and has month and year dropdowns, because transactions often go back years.

Frontend only. No API change.

## Tech Stack

- shadcn `popover` and `calendar` added with `pnpm dlx shadcn@4.23.0 add popover calendar -y`. This adds `react-day-picker` and `date-fns`.
- A wrapper `frontend/src/components/date-picker.tsx`. Generated files under `src/components/ui/` stay untouched.

## Project Structure

```text
frontend/src/components/ui/popover.tsx              → generated
frontend/src/components/ui/calendar.tsx             → generated
frontend/src/components/date-picker.tsx             → DatePicker wrapper (string value, min, max)
frontend/src/pages/transactions/TransactionFilters.tsx
frontend/src/pages/transactions/TransactionFormDialog.tsx
frontend/tests/DatePicker.test.tsx
```

## Testing Strategy

Vitest and Testing Library.

- `DatePicker`: shows the formatted value and a placeholder when empty; picking a day calls `onChange` with `YYYY-MM-DD` and closes the popover; days outside `min`/`max` are disabled; clicking the selected day does not clear it.
- `TransactionsPage`: picking a From date sends `date_from` and selects the Custom preset.

`pnpm test`, `pnpm run lint`, and `pnpm run build` pass.

## Success Criteria

- No `type="date"` input is left in `frontend/src`.
- From, To, and the transaction Date open a calendar popover and show the date as `Mar 10, 2026`.
- Filters and the transaction dialog send the same `YYYY-MM-DD` values as before.
