"use client"

import { useState } from "react"
import { ArrowLeft, ArrowUp, CircleCheck, PanelRightOpen, RotateCcw, ScrollText, Zap } from "lucide-react"
import { AiMark } from "@/components/ui/ai-mark"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller"
import { Panel } from "@/components/ui/surface"
import { Textarea } from "@/components/ui/textarea"
import { send as callApi } from "@/lib/api"
import { CHANNEL_LABEL } from "@/lib/channels"
import {
  useChange,
  useMessages,
  useQuickReplies,
  useSendReply,
  useSetOwner,
  useTeam,
} from "@/lib/queries"
import type { Conversation } from "@/lib/types"
import { AiRuns } from "./ai-runs"
import { CustomerAvatar } from "./customer-avatar"
import { MessageItem } from "./message-item"
import { AssigneeTag } from "./shared"

const MAX_LENGTH = 1000

export function ConversationView({
  conversation: c,
  onBack,
  onOpenDetails,
}: {
  conversation: Conversation
  onBack?: () => void
  onOpenDetails?: () => void
}) {
  const { data: messages = [] } = useMessages(c.id)
  const { data: team } = useTeam()
  const [showRuns, setShowRuns] = useState(false)
  const setOwner = useSetOwner(c.id)
  const setStatus = useChange((status: "open" | "resolved") =>
    callApi("PUT", `/conversations/${c.id}/status`, { status }),
  )
  const error = setOwner.error ?? setStatus.error

  return (
    <Panel>
      <header className="flex items-center gap-2 border-b px-4 py-3">
        {onBack && (
          <Button variant="ghost" size="icon" onClick={onBack} aria-label="Back to inbox">
            <ArrowLeft />
          </Button>
        )}
        <CustomerAvatar name={c.customer.name} channel={c.channel} />
        <div className="ml-1 min-w-0 flex-1">
          <p className="text-title truncate">{c.customer.name}</p>
          <p className="text-caption truncate">{CHANNEL_LABEL[c.channel]}</p>
        </div>
        <AssigneeTag conversation={c} className="hidden sm:inline-flex" />
        <Button
          variant="ghost"
          size="icon"
          aria-label="What the AI did"
          title="What the AI did"
          aria-pressed={showRuns}
          className={showRuns ? "bg-accent text-accent-foreground" : undefined}
          onClick={() => setShowRuns(!showRuns)}
        >
          <ScrollText />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label={c.resolved ? "Open again" : "Mark as resolved"}
          title={c.resolved ? "Open again" : "Mark as resolved"}
          onClick={() => setStatus.mutate(c.resolved ? "open" : "resolved")}
        >
          {c.resolved ? <RotateCcw /> : <CircleCheck />}
        </Button>
        {onOpenDetails && (
          <Button variant="ghost" size="icon" onClick={onOpenDetails} aria-label="Open details">
            <PanelRightOpen />
          </Button>
        )}
      </header>

      {showRuns ? (
        <AiRuns conversationId={c.id} />
      ) : (
        <>
          {c.summary && c.owner === "staff" && (
            <div className="glass-raised mx-4 mt-3 flex gap-2.5 rounded-xl px-3.5 py-2.5 text-sm leading-relaxed">
              <AiMark className="mt-0.5" />
              <p>
                <span className="text-ai font-medium">Summary for you · </span>
                <span className="text-muted-foreground">{c.summary}</span>
              </p>
            </div>
          )}
          <MessageScrollerProvider defaultScrollPosition="end" autoScroll>
            <MessageScroller className="min-h-0 flex-1">
              <MessageScrollerViewport>
                <MessageScrollerContent className="gap-4 px-4 py-5">
                  {messages.map((message) => (
                    <MessageScrollerItem key={message.id} messageId={message.id}>
                      <MessageItem
                        message={message}
                        author={team?.find((person) => person.id === message.senderId)?.name}
                      />
                    </MessageScrollerItem>
                  ))}
                </MessageScrollerContent>
              </MessageScrollerViewport>
              <MessageScrollerButton />
            </MessageScroller>
          </MessageScrollerProvider>
        </>
      )}

      <footer className="p-3 pt-0">
        {error && (
          <p role="alert" className="px-1 pb-2 text-sm text-destructive">
            {error.message}
          </p>
        )}
        {c.owner === "staff" ? (
          <Composer conversation={c} onHandToAI={() => setOwner.mutate("ai")} />
        ) : (
          <div className="ai-working flex flex-wrap items-center gap-3 rounded-xl bg-card px-4 py-3">
            <AiMark active />
            <p className="min-w-48 flex-1 text-sm text-muted-foreground">
              The AI agent is handling this conversation. Take it over to reply yourself.
            </p>
            <Button variant="brand" size="sm" onClick={() => setOwner.mutate("staff")}>
              Take over
            </Button>
          </div>
        )}
      </footer>
    </Panel>
  )
}

function Composer({ conversation: c, onHandToAI }: { conversation: Conversation; onHandToAI: () => void }) {
  const [text, setText] = useState("")
  const { data: quickReplies = [] } = useQuickReplies()
  const sendReply = useSendReply(c.id)
  const sendTemplate = useChange(() => callApi("POST", `/conversations/${c.id}/template`))
  const suggest = useChange(() => callApi<{ text: string }>("POST", `/conversations/${c.id}/suggestion`))
  const error = sendReply.error ?? sendTemplate.error ?? suggest.error

  const submit = () => {
    const reply = text.trim()
    if (!reply || sendReply.isPending) return
    // The text comes back if it could not be saved, unless something new was typed.
    sendReply.mutate(
      { text: reply, idempotencyKey: crypto.randomUUID() },
      { onError: () => setText((current) => current || reply) },
    )
    setText("")
  }

  const errorLine = error && (
    <p role="alert" className="px-1 pb-2 text-sm text-destructive">
      {error.message}
    </p>
  )

  if (!c.replyWindowOpen)
    return (
      <>
        {errorLine}
        <div className="glass-raised flex flex-wrap items-center gap-3 rounded-xl px-4 py-3">
          <p className="min-w-48 flex-1 text-sm text-muted-foreground">
            The customer wrote more than 24 hours ago, so {CHANNEL_LABEL[c.channel]} only allows an approved message.
          </p>
          <Button variant="brand" size="sm" disabled={sendTemplate.isPending} onClick={() => sendTemplate.mutate()}>
            Send follow-up
          </Button>
        </div>
      </>
    )

  return (
    <>
      {errorLine}
      <div className="glass-raised rounded-xl p-2 focus-within:border-primary/30">
        <Textarea
          value={text}
          maxLength={MAX_LENGTH}
          aria-label="Reply"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // isComposing: Enter that only confirms a word of an input method, e.g. Nepali typing.
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              submit()
            }
          }}
          placeholder="Type a reply…"
          className="min-h-12 resize-none border-0 bg-transparent shadow-none focus-visible:ring-0 dark:bg-transparent"
        />
        <div className="flex flex-wrap items-center gap-1 text-muted-foreground">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="sm" disabled={quickReplies.length === 0}>
                <Zap /> Quick replies
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-64">
              {quickReplies.map((quickReply) => (
                <DropdownMenuItem key={quickReply.id} onSelect={() => setText(quickReply.text)}>
                  {quickReply.title}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <Button
            variant="ghost"
            size="sm"
            disabled={suggest.isPending}
            onClick={() => suggest.mutate(undefined, { onSuccess: (suggestion) => setText(suggestion.text) })}
          >
            <AiMark active={suggest.isPending} /> {suggest.isPending ? "Writing…" : "Suggest a reply"}
          </Button>
          <Button variant="ghost" size="sm" onClick={onHandToAI}>
            <AiMark /> Hand to AI
          </Button>
          <Button variant="brand" size="icon-sm" className="ml-auto" onClick={submit} aria-label="Send" disabled={!text.trim()}>
            <ArrowUp />
          </Button>
        </div>
      </div>
    </>
  )
}
