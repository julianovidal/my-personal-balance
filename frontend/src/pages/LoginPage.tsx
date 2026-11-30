import { useEffect, useState, type FormEvent } from "react"
import { Navigate, useLocation, useNavigate } from "react-router-dom"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { useAuth } from "@/contexts/AuthContext"
import {
  AUTH_MESSAGES,
  getAuthError,
  getAuthErrorMessage,
  isEmailAlreadyRegistered,
} from "@/lib/auth-errors"
import type { LoginNotice } from "@/pages/ConfirmEmailPage"

type Mode = "login" | "register"
type View = "form" | "checkInbox" | "notConfirmed"

const NOTICE_TEXT: Record<LoginNotice, string> = {
  confirmed: AUTH_MESSAGES.confirmedNotice,
  invalidLink: AUTH_MESSAGES.invalidLinkNotice,
}

export function LoginPage() {
  const { user, login, register, resendConfirmation } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [mode, setMode] = useState<Mode>("login")
  const [view, setView] = useState<View>("form")
  const [name, setName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [info, setInfo] = useState("")
  const [resendResult, setResendResult] = useState("")
  const [submitting, setSubmitting] = useState(false)
  // Set by ConfirmEmailPage. Read once, then cleared so a refresh doesn't show it again.
  const [notice] = useState<LoginNotice | undefined>(
    () => (location.state as { notice?: LoginNotice } | null)?.notice
  )

  useEffect(() => {
    if (notice) navigate(".", { replace: true, state: null })
  }, [notice, navigate])

  if (user) return <Navigate to="/" replace />

  const isRegister = mode === "register"

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError("")
    setSubmitting(true)
    try {
      if (isRegister) {
        const result = await register(name, email, password)
        if (result.status === "PENDING") {
          setInfo(result.email_sent === false ? AUTH_MESSAGES.emailNotSent : AUTH_MESSAGES.checkInbox(email))
          setView("checkInbox")
          return
        }
      } else {
        await login(email, password)
      }
      navigate("/")
    } catch (err) {
      if (getAuthError(err)?.code === "EMAIL_NOT_CONFIRMED") {
        setInfo(getAuthErrorMessage(err))
        setResendResult("")
        setView("notConfirmed")
      } else if (isRegister && isEmailAlreadyRegistered(err)) {
        setError(AUTH_MESSAGES.duplicateEmail)
      } else {
        setError(getAuthErrorMessage(err))
      }
    } finally {
      setSubmitting(false)
    }
  }

  const resend = async () => {
    setSubmitting(true)
    setResendResult("")
    try {
      const result = await resendConfirmation(email, password)
      if (result.status === "already_confirmed") {
        await login(email, password)
        navigate("/")
        return
      }
      setResendResult(
        result.last_sent_at ? AUTH_MESSAGES.resendSent(result.last_sent_at) : AUTH_MESSAGES.sendFailed
      )
    } catch (err) {
      setResendResult(getAuthErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  const backToForm = () => {
    setView("form")
    setMode("login")
    setError("")
    setInfo("")
    setResendResult("")
  }

  const toggleMode = () => {
    setMode(isRegister ? "login" : "register")
    setError("")
  }

  const title = view === "form" ? (isRegister ? "Create account" : "Log in") : "Confirm your email"

  return (
    <div className="flex min-h-svh items-center justify-center bg-muted p-4 md:p-10">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <h1 className="font-heading text-xl font-semibold">{title}</h1>
          <CardDescription>Balance: track your money across all accounts.</CardDescription>
        </CardHeader>
        <CardContent>
          {view === "checkInbox" && (
            <FieldGroup>
              <p role="status" className="text-sm">
                {info}
              </p>
              <Button type="button" variant="link" onClick={backToForm}>
                {AUTH_MESSAGES.backToLogin}
              </Button>
            </FieldGroup>
          )}

          {view === "notConfirmed" && (
            <FieldGroup>
              <p className="text-sm">{info}</p>
              <Button type="button" className="w-full" disabled={submitting} onClick={resend}>
                {AUTH_MESSAGES.resendButton}
              </Button>
              {resendResult && (
                <p role="status" className="text-sm text-muted-foreground">
                  {resendResult}
                </p>
              )}
              <Button type="button" variant="link" onClick={backToForm}>
                {AUTH_MESSAGES.backToLogin}
              </Button>
            </FieldGroup>
          )}

          {view === "form" && (
            <form onSubmit={submit}>
              <FieldGroup>
                {notice && (
                  <p role="status" className="text-sm">
                    {NOTICE_TEXT[notice]}
                  </p>
                )}
                {isRegister && (
                  <Field>
                    <FieldLabel htmlFor="name">Name</FieldLabel>
                    <Input
                      id="name"
                      autoComplete="name"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                    />
                  </Field>
                )}
                <Field>
                  <FieldLabel htmlFor="email">Email</FieldLabel>
                  <Input
                    id="email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="password">Password</FieldLabel>
                  <Input
                    id="password"
                    type="password"
                    autoComplete={isRegister ? "new-password" : "current-password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                </Field>
                {error && (
                  <p role="alert" className="text-sm text-destructive">
                    {error}
                  </p>
                )}
                <Button type="submit" className="w-full" disabled={submitting}>
                  {isRegister ? "Create account" : "Log in"}
                </Button>
                <Button type="button" variant="link" onClick={toggleMode}>
                  {isRegister ? "Already have an account? Log in" : "Need an account? Register"}
                </Button>
              </FieldGroup>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
