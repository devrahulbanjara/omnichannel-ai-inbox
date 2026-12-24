"use client"

import { useState } from "react"
import { X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Panel, Tile } from "@/components/ui/surface"
import { Textarea } from "@/components/ui/textarea"
import { PageHeader } from "@/components/workspace/app-shell"
import { send } from "@/lib/api"
import { formatTime } from "@/lib/from-api"
import { useAuditLog, useChange, useMe, useOrganization, useQuickReplies, useStoreInfo } from "@/lib/queries"

export default function SettingsPage() {
  const { data: me } = useMe()
  const isOwner = me?.role === "owner"
  const { data: organization } = useOrganization()
  const { data: info = [] } = useStoreInfo()
  const { data: quickReplies = [] } = useQuickReplies()
  const { data: auditLog = [] } = useAuditLog(isOwner)
  const switchAi = useChange((enabled: boolean) => send("PUT", "/organization/ai", { ai_enabled: enabled }))
  const saveInfo = useChange((entry: Entry) => send("PUT", "/organization/info", { topic: entry.title, text: entry.text }))
  const deleteInfo = useChange((id: string) => send("DELETE", `/organization/info/${id}`))
  const saveReply = useChange((entry: Entry) => send("POST", "/organization/quick-replies", entry))
  const deleteReply = useChange((id: string) => send("DELETE", `/organization/quick-replies/${id}`))
  const enabled = organization?.ai_enabled ?? true

  return (
    <Panel>
      <PageHeader title="Settings" />
      <div className="mx-auto w-full max-w-3xl min-h-0 flex-1 space-y-8 overflow-y-auto p-5">
        {!isOwner && <p className="text-caption">Only the store owner can change the AI and the store information.</p>}
        <Group
          title="AI agent"
          hint="When it is off, every new message waits for staff."
          error={switchAi.error}
        >
          <Tile className="flex items-center justify-between p-3">
            <span className="text-sm">The AI is {enabled ? "answering customers" : "switched off"}</span>
            <Button
              variant={enabled ? "outline" : "brand"}
              disabled={!isOwner || switchAi.isPending}
              onClick={() => switchAi.mutate(!enabled)}
            >
              {enabled ? "Switch off" : "Switch on"}
            </Button>
          </Tile>
        </Group>

        <Group
          title="Store information"
          hint="The AI answers questions about the store only from this text. Saving a topic again replaces it."
          error={saveInfo.error ?? deleteInfo.error}
        >
          {info.map((entry) => (
            <EntryTile
              key={entry.id}
              title={entry.topic}
              text={entry.text}
              onDelete={isOwner ? () => deleteInfo.mutate(entry.id) : undefined}
            />
          ))}
          {isOwner && <EntryForm titleLabel="Topic" onSave={(entry) => saveInfo.mutate(entry)} />}
        </Group>

        <Group title="Quick replies" hint="Ready texts for staff." error={saveReply.error ?? deleteReply.error}>
          {quickReplies.map((entry) => (
            <EntryTile key={entry.id} title={entry.title} text={entry.text} onDelete={() => deleteReply.mutate(entry.id)} />
          ))}
          <EntryForm titleLabel="Title" onSave={(entry) => saveReply.mutate(entry)} />
        </Group>

        {isOwner && (
          <Group title="Audit log" hint="Who changed what. Nobody can edit it here.">
            <ul className="space-y-1 text-sm">
              {auditLog.map((entry) => (
                <li key={entry.id} className="flex flex-wrap gap-x-2">
                  <span className="text-meta w-14 tabular-nums">{formatTime(entry.created_at)}</span>
                  <span className="font-medium">{entry.user_name}</span>
                  <span>{entry.action}</span>
                  <span className="text-muted-foreground">
                    {entry.target} {entry.detail && `· ${entry.detail}`}
                  </span>
                </li>
              ))}
            </ul>
            {auditLog.length === 0 && <p className="text-caption">Nothing yet</p>}
          </Group>
        )}
      </div>
    </Panel>
  )
}

type Entry = { title: string; text: string }

function Group({
  title,
  hint,
  error,
  children,
}: {
  title: string
  hint: string
  error?: Error | null
  children: React.ReactNode
}) {
  return (
    <section className="space-y-2.5">
      <div>
        <h2 className="text-sm font-semibold">{title}</h2>
        <p className="text-caption">{hint}</p>
      </div>
      {children}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error.message}
        </p>
      )}
    </section>
  )
}

function EntryTile({ title, text, onDelete }: Entry & { onDelete?: () => void }) {
  return (
    <Tile className="flex items-start gap-2 p-3">
      <div className="flex-1">
        <p className="text-sm font-medium">{title}</p>
        <p className="text-sm whitespace-pre-wrap text-muted-foreground">{text}</p>
      </div>
      {onDelete && (
        <Button variant="ghost" size="icon-xs" aria-label={`Delete ${title}`} onClick={onDelete}>
          <X />
        </Button>
      )}
    </Tile>
  )
}

function EntryForm({ titleLabel, onSave }: { titleLabel: string; onSave: (entry: Entry) => void }) {
  const [title, setTitle] = useState("")
  const [text, setText] = useState("")
  return (
    <form
      className="space-y-2"
      onSubmit={(event) => {
        event.preventDefault()
        onSave({ title: title.trim(), text: text.trim() })
        setTitle("")
        setText("")
      }}
    >
      <Input required maxLength={60} aria-label={titleLabel} placeholder={titleLabel} value={title} onChange={(e) => setTitle(e.target.value)} />
      <Textarea required maxLength={1000} aria-label="Text" placeholder="Text" value={text} onChange={(e) => setText(e.target.value)} />
      <Button type="submit" variant="outline" disabled={!title.trim() || !text.trim()}>
        Save
      </Button>
    </form>
  )
}
