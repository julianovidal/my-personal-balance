import { useEffect, useRef, useState } from "react"
import { isAxiosError } from "axios"
import { Link, useLocation, useNavigate } from "react-router-dom"

import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { useAuth } from "@/contexts/AuthContext"
import { GENERIC_ERROR_MESSAGE, NETWORK_ERROR_MESSAGE } from "@/lib/auth-errors"

export type LoginNotice = "confirmed" | "invalidLink"

function tokenFromHash(hash: string) {
  return new URLSearchParams(hash.replace(/^#/, "")).get("token") ?? ""
}

/**
 * Opened from the confirmation email: /confirm-email#token=<raw>. The token is in the
 * fragment so it never reaches a server log. It posts the token once, then goes to /login.
 */
export function ConfirmEmailPage() {
  const { confirmEmail } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const started = useRef(false)
  const [error, setError] = useState("")

  useEffect(() => {
    // StrictMode runs effects twice; the ref keeps this to one POST.
    if (started.current) return
    started.current = true

    const token = tokenFromHash(location.hash)
    const toLogin = (notice: LoginNotice) => navigate("/login", { replace: true, state: { notice } })
    if (!token) {
      toLogin("invalidLink")
      return
    }
    // Drop the token from the address bar before posting.
    navigate({ hash: "" }, { replace: true })
    confirmEmail(token)
      .then(() => toLogin("confirmed"))
      .catch((err: unknown) => {
        if (isAxiosError(err) && !err.response) setError(NETWORK_ERROR_MESSAGE)
        else if (isAxiosError(err) && err.response && err.response.status < 500) toLogin("invalidLink")
        else setError(GENERIC_ERROR_MESSAGE)
      })
  }, [confirmEmail, location.hash, navigate])

  return (
    <div className="flex min-h-svh items-center justify-center bg-muted p-4 md:p-10">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <h1 className="font-heading text-xl font-semibold">Confirm your email</h1>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {error ? (
            <>
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
              <Link to="/login" className="text-sm underline underline-offset-4">
                Go to log in
              </Link>
            </>
          ) : (
            <p role="status" className="text-sm text-muted-foreground">
              Confirming your email…
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
