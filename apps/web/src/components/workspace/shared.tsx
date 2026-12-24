import { CircleCheck, Hand, UserRound } from "lucide-react"
import { AiMark } from "@/components/ui/ai-mark"
import { Tag } from "@/components/ui/tag"
import { words } from "@/lib/channels"
import { useTeam } from "@/lib/queries"
import type { Conversation } from "@/lib/types"

export function AssigneeTag({ conversation: c, className }: { conversation: Conversation; className?: string }) {
  const { data: team } = useTeam()

  if (c.resolved)
    return (
      <Tag tone="success" className={className}>
        <CircleCheck /> Resolved
      </Tag>
    )
  if (c.handoffReason)
    return (
      <Tag tone="danger" className={className}>
        <Hand /> {words(c.handoffReason)}
      </Tag>
    )
  if (c.owner === "ai")
    return (
      <Tag tone="brand" className={className}>
        <AiMark /> AI agent
      </Tag>
    )
  return (
    <Tag className={className}>
      <UserRound /> {team?.find((person) => person.id === c.assignedUserId)?.name ?? "Nobody yet"}
    </Tag>
  )
}
