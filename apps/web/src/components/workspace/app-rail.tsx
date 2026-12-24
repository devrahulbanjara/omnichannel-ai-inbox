"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { ChartNoAxesColumn, Inbox, LogOut, Moon, Settings, ShoppingBag, Sun } from "lucide-react"
import { useTheme } from "next-themes"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import type { ApiUser } from "@/lib/api"
import { useLogout } from "@/lib/queries"
import { cn } from "@/lib/utils"

const NAV = [
  { label: "Inbox", href: "/", icon: Inbox },
  { label: "Orders", href: "/orders", icon: ShoppingBag },
  { label: "Analytics", href: "/analytics", icon: ChartNoAxesColumn },
  { label: "Settings", href: "/settings", icon: Settings },
]

const RAIL_BUTTON = "rounded-xl text-muted-foreground"

function WithTooltip({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent side="right">{label}</TooltipContent>
    </Tooltip>
  )
}

export function AppRail({ user }: { user: ApiUser }) {
  const { resolvedTheme, setTheme } = useTheme()
  const pathname = usePathname()
  const logout = useLogout()

  return (
    <nav
      aria-label="Main"
      className="glass flex shrink-0 items-center gap-1 rounded-2xl px-3 py-2 md:w-16 md:flex-col md:px-0 md:py-3"
    >
      {NAV.map(({ label, href, icon: Icon }) => {
        const active = pathname === href
        return (
          <WithTooltip key={href} label={label}>
            <Button
              asChild
              variant="ghost"
              size="icon-lg"
              className={cn(RAIL_BUTTON, active && "bg-accent text-accent-foreground")}
            >
              <Link href={href} aria-label={label} aria-current={active ? "page" : undefined}>
                <Icon />
              </Link>
            </Button>
          </WithTooltip>
        )
      })}
      <div className="ml-auto flex items-center gap-1 md:mt-auto md:ml-0 md:flex-col">
        <WithTooltip label="Toggle theme">
          <Button
            variant="ghost"
            size="icon-lg"
            aria-label="Toggle theme"
            className={RAIL_BUTTON}
            onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
          >
            <Sun className="dark:hidden" />
            <Moon className="hidden dark:block" />
          </Button>
        </WithTooltip>
        <WithTooltip label="Log out">
          <Button variant="ghost" size="icon-lg" aria-label="Log out" className={RAIL_BUTTON} onClick={() => logout.mutate()}>
            <LogOut />
          </Button>
        </WithTooltip>
        <WithTooltip label={`${user.name} (${user.role})`}>
          <Avatar className="size-8 md:mt-2">
            <AvatarFallback className="bg-brand text-xs font-medium text-white">
              {user.name.slice(0, 2).toUpperCase()}
            </AvatarFallback>
          </Avatar>
        </WithTooltip>
      </div>
    </nav>
  )
}
