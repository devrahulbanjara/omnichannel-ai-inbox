"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Panel } from "@/components/ui/surface"
import { ApiError } from "@/lib/api"
import { useLiveUpdates, useLogin, useMe } from "@/lib/queries"
import { AppRail } from "./app-rail"

// Every page: checks the login, then shows the rail and the page.
export function AppShell({ children }: { children: React.ReactNode }) {
  const { data: me, error, isPending } = useMe()

  if (error instanceof ApiError && error.status === 401) return <LoginScreen />
  if (isPending) return <StatusMessage title="Loading…" />
  if (!me) return <StatusMessage title="Could not reach the API" detail={error?.message} />
  return (
    <SignedIn>
      <AppRail user={me} />
      <div className="min-h-0 min-w-0 flex-1">{children}</div>
    </SignedIn>
  )
}

function SignedIn({ children }: { children: React.ReactNode }) {
  useLiveUpdates()
  return <main className="flex h-dvh flex-col-reverse gap-2 p-3 md:flex-row">{children}</main>
}

export function StatusMessage({ title, detail }: { title: string; detail?: string }) {
  return (
    <div className="flex h-full min-h-60 items-center justify-center p-6 text-center">
      <div className="space-y-1">
        <p className="text-sm font-medium">{title}</p>
        {detail && <p className="text-sm text-muted-foreground">{detail}</p>}
      </div>
    </div>
  )
}

export function PageHeader({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <header className="flex flex-wrap items-center gap-3 border-b px-5 py-4">
      <h1 className="text-title flex-1">{title}</h1>
      {children}
    </header>
  )
}

function LoginScreen() {
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const login = useLogin()

  return (
    <main className="flex h-dvh items-center justify-center p-4">
      <Panel className="h-auto w-full max-w-sm p-6">
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            login.mutate({ email, password })
          }}
        >
          <h1 className="text-title">Log in to the inbox</h1>
          <label className="block space-y-1.5 text-sm font-medium">
            Email
            <Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="block space-y-1.5 text-sm font-medium">
            Password
            <Input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {login.error && (
            <p role="alert" className="text-sm text-destructive">
              {login.error.message}
            </p>
          )}
          <Button type="submit" variant="brand" size="lg" className="w-full" disabled={login.isPending}>
            Log in
          </Button>
        </form>
      </Panel>
    </main>
  )
}
