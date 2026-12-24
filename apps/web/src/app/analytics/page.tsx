"use client"

import { useState } from "react"
import { Panel, Tile } from "@/components/ui/surface"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { PageHeader, StatusMessage } from "@/components/workspace/app-shell"
import type { ApiAnalytics } from "@/lib/api"
import { npr, words } from "@/lib/channels"
import { useAnalytics } from "@/lib/queries"

const DAY_MS = 24 * 3600 * 1000
const dayInNepal = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kathmandu" })

const duration = (seconds: number | null) => {
  if (seconds === null) return "–"
  return seconds < 90 ? `${Math.round(seconds)} s` : `${Math.round(seconds / 60)} min`
}

export default function AnalyticsPage() {
  const [days, setDays] = useState(7)
  const { data, error } = useAnalytics(days)

  return (
    <Panel>
      <PageHeader title="Analytics">
        <Tabs value={String(days)} onValueChange={(value) => setDays(Number(value))}>
          <TabsList>
            <TabsTrigger value="7">7 days</TabsTrigger>
            <TabsTrigger value="30">30 days</TabsTrigger>
          </TabsList>
        </Tabs>
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {error && <StatusMessage title="Could not load the numbers" detail={error.message} />}
        {data && <Numbers data={data} days={days} />}
      </div>
    </Panel>
  )
}

function Numbers({ data, days }: { data: ApiAnalytics; days: number }) {
  const tiles = [
    { label: "Customer messages", value: data.customer_messages.toLocaleString() },
    { label: "Median time to answer", value: duration(data.median_reply_seconds) },
    { label: "Answers by the AI", value: data.ai_messages.toLocaleString() },
    { label: "Answers by staff", value: data.staff_messages.toLocaleString() },
    { label: "AI runs handed to staff", value: `${data.handoffs} of ${data.ai_runs}` },
    { label: "Orders", value: data.orders.toLocaleString() },
    { label: "Sales", value: npr(data.sales) },
    { label: "AI tokens used", value: data.tokens.toLocaleString() },
  ]
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {tiles.map((tile) => (
          <Tile key={tile.label} className="p-4">
            <p className="text-caption">{tile.label}</p>
            <p className="text-2xl font-semibold">{tile.value}</p>
          </Tile>
        ))}
      </div>
      <Tile className="p-4">
        <h2 className="text-sm font-medium">Customer messages per day</h2>
        <DayBars counts={data.messages_per_day} days={days} />
      </Tile>
      {data.handoff_reasons.length > 0 && (
        <Tile className="space-y-2 p-4">
          <h2 className="text-sm font-medium">Why the AI called staff</h2>
          <ReasonBars reasons={data.handoff_reasons} />
        </Tile>
      )}
    </div>
  )
}

function DayBars({ counts, days }: { counts: ApiAnalytics["messages_per_day"]; days: number }) {
  const [now] = useState(() => Date.now())
  const countOf = new Map(counts.map((entry) => [entry.day, entry.count]))
  // The API leaves out days without messages.
  const bars = Array.from({ length: days }, (_, index) => {
    const date = new Date(now - (days - 1 - index) * DAY_MS)
    const label = date.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "Asia/Kathmandu" })
    return { label, count: countOf.get(dayInNepal.format(date)) ?? 0 }
  })
  const highest = Math.max(1, ...bars.map((bar) => bar.count))

  return (
    <ul className="mt-3 flex gap-0.5">
      {bars.map((bar, index) => (
        <li key={bar.label} className="min-w-0 flex-1">
          <Tooltip>
            <TooltipTrigger asChild>
              <button aria-label={`${bar.label}: ${bar.count} messages`} className="group flex h-40 w-full flex-col items-center justify-end border-b">
                {bar.count === highest && <span className="text-meta tabular-nums">{bar.count}</span>}
                <span
                  className="w-full max-w-6 rounded-t-sm bg-primary group-hover:opacity-80"
                  style={{ height: `${(bar.count / highest) * 85}%` }}
                />
              </button>
            </TooltipTrigger>
            <TooltipContent>
              {bar.label}: {bar.count}
            </TooltipContent>
          </Tooltip>
          <p className="text-meta mt-1 h-4 text-center whitespace-nowrap">
            {(days <= 7 || index % 7 === 0) && bar.label}
          </p>
        </li>
      ))}
    </ul>
  )
}

function ReasonBars({ reasons }: { reasons: ApiAnalytics["handoff_reasons"] }) {
  const highest = Math.max(...reasons.map((reason) => reason.count))
  return (
    <ul className="space-y-2 text-sm">
      {reasons.map((reason) => (
        <li key={reason.name} className="grid grid-cols-[9rem_1fr_2rem] items-center gap-3">
          <span>{words(reason.name)}</span>
          <span className="h-3 rounded-r-sm bg-primary" style={{ width: `${(reason.count / highest) * 100}%` }} />
          <span className="text-right tabular-nums">{reason.count}</span>
        </li>
      ))}
    </ul>
  )
}
