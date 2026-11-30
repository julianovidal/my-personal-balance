import type { ReactElement } from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render } from "@testing-library/react"
import { MemoryRouter, parsePath } from "react-router-dom"

import { ThemeProvider } from "@/components/theme-provider"
import { TooltipProvider } from "@/components/ui/tooltip"

/** `state` becomes the initial entry's location state, as `navigate(to, { state })` would set it. */
export function renderWithProviders(
  ui: ReactElement,
  { route = "/", state }: { route?: string; state?: unknown } = {}
) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const entry = state === undefined ? route : { ...parsePath(route), state }
  return render(
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider>
          <MemoryRouter initialEntries={[entry]}>{ui}</MemoryRouter>
        </TooltipProvider>
      </QueryClientProvider>
    </ThemeProvider>
  )
}
