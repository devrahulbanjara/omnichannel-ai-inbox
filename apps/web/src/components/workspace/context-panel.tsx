"use client"

import { useState } from "react"
import { Phone, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Panel, Tile } from "@/components/ui/surface"
import { Tag } from "@/components/ui/tag"
import { send } from "@/lib/api"
import { words } from "@/lib/channels"
import { formatTime } from "@/lib/from-api"
import { useChange, useCustomerOrders, useFacts, useNotes, useSameCustomer, useTeam } from "@/lib/queries"
import type { Conversation } from "@/lib/types"
import { CustomerAvatar } from "./customer-avatar"
import { OrderCard } from "./order-card"

function Section({ title, error, children }: { title: string; error?: Error | null; children: React.ReactNode }) {
  return (
    <section className="space-y-2.5 border-t p-4">
      <h3 className="text-overline">{title}</h3>
      {children}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error.message}
        </p>
      )}
    </section>
  )
}

// One text field that is saved with Enter and then empty again.
function AddField({ label, maxLength, onAdd }: { label: string; maxLength: number; onAdd: (text: string) => void }) {
  const [text, setText] = useState("")
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (!text.trim()) return
        onAdd(text.trim())
        setText("")
      }}
    >
      <Input
        value={text}
        maxLength={maxLength}
        aria-label={label}
        placeholder={`${label}…`}
        onChange={(e) => setText(e.target.value)}
      />
    </form>
  )
}

export function ContextPanel({
  conversation: c,
  onClose,
  solid,
}: {
  conversation: Conversation
  onClose?: () => void
  solid?: boolean
}) {
  return (
    <Panel solid={solid} className="overflow-y-auto">
      <div className="relative flex flex-col items-center px-4 pt-6 pb-4 text-center">
        {onClose && (
          <Button variant="ghost" size="icon-sm" onClick={onClose} className="absolute top-3 right-3" aria-label="Close">
            <X />
          </Button>
        )}
        <CustomerAvatar name={c.customer.name} channel={c.channel} size="lg" />
        <p className="text-title mt-3">{c.customer.name}</p>
        {c.customer.phone && (
          <p className="text-caption flex items-center gap-1.5">
            <Phone className="size-3.5" /> {c.customer.phone}
          </p>
        )}
      </div>
      <SameCustomer conversationId={c.id} />
      {c.owner === "staff" && <AssigneePicker conversation={c} />}
      <Labels conversation={c} />
      <Facts conversationId={c.id} />
      <Orders conversationId={c.id} />
      <Notes conversationId={c.id} />
    </Panel>
  )
}

function SameCustomer({ conversationId }: { conversationId: string }) {
  const { data: others = [] } = useSameCustomer(conversationId)
  const merge = useChange((otherId: string) =>
    send("POST", `/conversations/${conversationId}/same-customer`, { other_customer_id: otherId }),
  )
  if (others.length === 0) return null

  return (
    <Section title="Same person?" error={merge.error}>
      {others.map((other) => (
        <Tile key={other.id}>
          <p className="text-sm">
            {other.name} uses the same phone number{other.phone && ` (${other.phone})`}.
          </p>
          <Button size="sm" variant="outline" disabled={merge.isPending} onClick={() => merge.mutate(other.id)}>
            Yes, join them
          </Button>
        </Tile>
      ))}
    </Section>
  )
}

function AssigneePicker({ conversation: c }: { conversation: Conversation }) {
  const { data: team = [] } = useTeam()
  const assign = useChange((userId: string | null) =>
    send("PUT", `/conversations/${c.id}/assignee`, { user_id: userId }),
  )
  return (
    <Section title="Who takes care" error={assign.error}>
      <select
        aria-label="Who takes care"
        className="h-8 w-full rounded-lg border border-input bg-card px-2 text-sm"
        value={c.assignedUserId ?? ""}
        onChange={(e) => assign.mutate(e.target.value || null)}
      >
        <option value="">Nobody yet</option>
        {team.map((person) => (
          <option key={person.id} value={person.id}>
            {person.name}
          </option>
        ))}
      </select>
    </Section>
  )
}

function Labels({ conversation: c }: { conversation: Conversation }) {
  const save = useChange((labels: string[]) => send("PUT", `/conversations/${c.id}/labels`, { labels }))
  return (
    <Section title="Labels" error={save.error}>
      {c.labels.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {c.labels.map((label) => (
            <Tag key={label}>
              {label}
              <button
                aria-label={`Remove label ${label}`}
                onClick={() => save.mutate(c.labels.filter((other) => other !== label))}
              >
                <X className="size-3" />
              </button>
            </Tag>
          ))}
        </div>
      )}
      <AddField label="Add a label" maxLength={30} onAdd={(label) => save.mutate([...c.labels, label])} />
    </Section>
  )
}

function Facts({ conversationId }: { conversationId: string }) {
  const { data: facts = [] } = useFacts(conversationId)
  const forget = useChange((factId: string) =>
    send("DELETE", `/conversations/${conversationId}/customer-facts/${factId}`),
  )
  return (
    <Section title="What the AI remembers" error={forget.error}>
      {facts.length === 0 && <p className="text-caption">Nothing yet</p>}
      {facts.map((fact) => (
        <div key={fact.id} className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">{words(fact.kind)}</span>
          <span className="flex-1">{fact.value}</span>
          <Button variant="ghost" size="icon-xs" aria-label={`Forget ${words(fact.kind)}`} onClick={() => forget.mutate(fact.id)}>
            <X />
          </Button>
        </div>
      ))}
    </Section>
  )
}

function Orders({ conversationId }: { conversationId: string }) {
  const { data: orders = [] } = useCustomerOrders(conversationId)
  return (
    <Section title="Orders">
      {orders.length === 0 && <p className="text-caption">None yet</p>}
      {orders.map((order) => (
        <OrderCard key={order.id} order={order} />
      ))}
    </Section>
  )
}

function Notes({ conversationId }: { conversationId: string }) {
  const { data: notes = [] } = useNotes(conversationId)
  const { data: team } = useTeam()
  const add = useChange((text: string) => send("POST", `/conversations/${conversationId}/notes`, { text }))
  return (
    <Section title="Notes for the team" error={add.error}>
      {notes.map((note) => (
        <Tile key={note.id}>
          <div className="text-meta flex justify-between">
            <span className="font-medium text-foreground">
              {team?.find((person) => person.id === note.author_id)?.name}
            </span>
            {formatTime(note.created_at)}
          </div>
          <p className="text-sm leading-snug whitespace-pre-wrap">{note.text}</p>
        </Tile>
      ))}
      <AddField label="Add a note" maxLength={1000} onAdd={(text) => add.mutate(text)} />
    </Section>
  )
}
