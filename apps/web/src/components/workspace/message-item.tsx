import Image from "next/image"
import { Check, CheckCheck, Clock, TriangleAlert } from "lucide-react"
import { AiMark } from "@/components/ui/ai-mark"
import { Bubble, BubbleContent } from "@/components/ui/bubble"
import { Markdown } from "@/components/ui/markdown"
import { Message, MessageAvatar, MessageContent, MessageFooter } from "@/components/ui/message"
import { Tag } from "@/components/ui/tag"
import type { Message as MessageT } from "@/lib/types"

function Status({ status, error }: Pick<MessageT, "status" | "error">) {
  if (!status) return null
  if (status === "queued") return <Clock className="size-3.5" aria-label="Sending" />
  if (status === "failed")
    return (
      <Tag tone="danger" title={error}>
        <TriangleAlert /> Not delivered{error && ` · ${error}`}
      </Tag>
    )
  if (status === "unknown")
    return (
      <Tag tone="warning" title={error}>
        <TriangleAlert /> Maybe not delivered. Check before sending again
      </Tag>
    )
  if (status === "sent") return <Check className="size-3.5" aria-label="Sent" />
  return <CheckCheck className="size-3.5 text-primary" aria-label="Read" />
}

export function MessageItem({ message: m, author }: { message: MessageT; author?: string }) {
  const outgoing = m.sender !== "customer"
  const fromAI = m.sender === "ai"

  return (
    <Message align={outgoing ? "end" : "start"}>
      {fromAI && (
        <MessageAvatar className="glass-raised size-7 min-w-7">
          <AiMark />
        </MessageAvatar>
      )}
      <MessageContent>
          <Bubble
            align={outgoing ? "end" : "start"}
            variant={fromAI ? "ai" : outgoing ? "brand" : "incoming"}
            className="max-w-[min(80%,34rem)]"
          >
            <BubbleContent className="rounded-2xl px-3.5 py-2.5">
              {/* Customer text is untrusted, so it stays plain; store replies may use markdown. */}
              {outgoing ? <Markdown text={m.text} /> : <p className="whitespace-pre-wrap">{m.text}</p>}
            </BubbleContent>
          </Bubble>
          {m.cards.length > 0 && (
            <ul className="flex max-w-full gap-2 self-end overflow-x-auto pb-1">
              {m.cards.map((card) => (
                <li key={card.title} className="w-36 shrink-0 overflow-hidden rounded-xl border bg-card text-xs">
                  <Image src={card.image_url} alt="" width={144} height={112} unoptimized className="h-28 w-full object-cover" />
                  <div className="p-2">
                    <p className="font-medium">{card.title}</p>
                    <p className="text-muted-foreground tabular-nums">{card.price}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        <MessageFooter className="gap-1.5 px-1">
          {author && <span>{author}</span>}
          <span className="tabular-nums">{m.at}</span>
          <Status status={m.status} error={m.error} />
        </MessageFooter>
      </MessageContent>
    </Message>
  )
}
