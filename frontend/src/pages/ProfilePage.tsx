import { MonitorIcon, MoonIcon, SunIcon } from "lucide-react"

import { useTheme } from "@/components/theme-provider"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { useAuth } from "@/contexts/AuthContext"
import { getInitials } from "@/lib/nav"

const THEMES = [
  { value: "light", label: "Light", icon: SunIcon },
  { value: "dark", label: "Dark", icon: MoonIcon },
  { value: "system", label: "System", icon: MonitorIcon },
] as const

export function ProfilePage() {
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      <AccountCard />
      <AppearanceCard />
    </div>
  )
}

function AccountCard() {
  const { user } = useAuth()
  if (!user) return null

  return (
    <Card>
      <CardHeader>
        <CardTitle>Account</CardTitle>
        <CardDescription>Your name and email can't be changed here yet.</CardDescription>
      </CardHeader>
      <CardContent className="flex items-center gap-3">
        <Avatar className="size-12 rounded-lg">
          <AvatarFallback className="rounded-lg text-base">
            {getInitials(user.name, user.email)}
          </AvatarFallback>
        </Avatar>
        <dl className="grid min-w-0 text-sm">
          <dt className="sr-only">Name</dt>
          <dd className="truncate font-medium">{user.name}</dd>
          <dt className="sr-only">Email</dt>
          <dd className="truncate text-muted-foreground">{user.email}</dd>
        </dl>
      </CardContent>
    </Card>
  )
}

function AppearanceCard() {
  const { theme, setTheme } = useTheme()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Appearance</CardTitle>
        <CardDescription>System follows your device setting.</CardDescription>
      </CardHeader>
      <CardContent>
        <ToggleGroup
          aria-label="Theme"
          variant="outline"
          value={[theme]}
          onValueChange={(values) => {
            const next = THEMES.find((t) => t.value === values[0])
            if (next) setTheme(next.value)
          }}
        >
          {THEMES.map(({ value, label, icon: Icon }) => (
            <ToggleGroupItem key={value} value={value} aria-label={label}>
              <Icon />
              {label}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </CardContent>
    </Card>
  )
}
