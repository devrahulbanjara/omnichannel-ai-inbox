"use client"

import { Button } from "@/components/ui/button"
import { Tile } from "@/components/ui/surface"
import { Tag, type Tone } from "@/components/ui/tag"
import { type ApiOrder, send } from "@/lib/api"
import { npr, words } from "@/lib/channels"
import { formatTime } from "@/lib/from-api"
import { useChange } from "@/lib/queries"

type Status = ApiOrder["status"]

const STATUS_TONE: Record<Status, Tone> = {
  quoted: "neutral",
  placed: "info",
  packed: "info",
  shipped: "brand",
  delivered: "success",
  cancelled: "neutral",
}
const PAYMENT_TONE: Record<NonNullable<ApiOrder["payment"]>["status"], Tone> = {
  pending: "warning",
  review: "warning",
  paid: "success",
  expired: "neutral",
  needs_refund: "danger",
}
const METHOD: Record<ApiOrder["payment_method"], string> = { cod: "Cash on delivery", wallet: "FoneDey", qr: "QR payment" }
const NEXT_STATUS: Partial<Record<Status, Status>> = { placed: "packed", packed: "shipped", shipped: "delivered" }

export function OrderCard({ order }: { order: ApiOrder }) {
  const setStatus = useChange((status: Status) => send("PUT", `/orders/${order.id}/status`, { status }))
  const decide = useChange((approved: boolean) => send("POST", `/orders/${order.id}/receipt`, { approved }))
  const next = NEXT_STATUS[order.status]
  const busy = setStatus.isPending || decide.isPending
  const error = setStatus.error ?? decide.error

  return (
    <Tile className="space-y-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="flex-1 text-sm font-semibold">#{order.number}</span>
        <Tag tone={STATUS_TONE[order.status]}>{words(order.status)}</Tag>
        {order.payment && <Tag tone={PAYMENT_TONE[order.payment.status]}>Payment: {words(order.payment.status)}</Tag>}
      </div>
      <ul className="text-sm">
        {order.items.map((item) => (
          <li key={item.title} className="flex justify-between gap-2">
            <span>
              {item.quantity} × {item.title}
            </span>
            <span className="tabular-nums">{npr(item.unit_price * item.quantity)}</span>
          </li>
        ))}
      </ul>
      <div className="text-caption flex justify-between gap-2">
        <span>Delivery {npr(order.delivery_fee)}</span>
        <span className="font-semibold text-foreground tabular-nums">Total {npr(order.total)}</span>
      </div>
      <p className="text-caption">
        {order.recipient}, {order.phone} · {order.address}, {order.city}
      </p>
      <p className="text-meta">
        {METHOD[order.payment_method]} · {formatTime(order.placed_at)}
      </p>

      {order.payment?.status === "review" && (
        <div className="space-y-2 rounded-md bg-warning-subtle p-2 text-sm">
          <p>
            The customer says they paid. Look for code <strong>{order.payment.transaction_code}</strong> and{" "}
            {npr(order.payment.amount)} in your own account first.
          </p>
          <div className="flex gap-1.5">
            <Button size="sm" disabled={busy} onClick={() => decide.mutate(true)}>
              Money arrived
            </Button>
            <Button size="sm" variant="outline" disabled={busy} onClick={() => decide.mutate(false)}>
              Not found
            </Button>
          </div>
        </div>
      )}
      {next && (
        <div className="flex gap-1.5">
          <Button size="sm" variant="outline" disabled={busy} onClick={() => setStatus.mutate(next)}>
            Mark as {next}
          </Button>
          {order.status !== "shipped" && (
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => setStatus.mutate("cancelled")}>
              Cancel order
            </Button>
          )}
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error.message}
        </p>
      )}
    </Tile>
  )
}
