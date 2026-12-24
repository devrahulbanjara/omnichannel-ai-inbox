import Image from "next/image"
import { MessageCircle } from "lucide-react"
import type { ChannelType } from "@/lib/types"
import { cn } from "@/lib/utils"

export function ChannelIcon({ channel, className }: { channel: ChannelType; className?: string }) {
  if (channel === "rahulcoolgram")
    return (
      <Image src="/channels/rahulcoolgram.png" alt="" width={16} height={16} className={cn("size-4 shrink-0 rounded-sm", className)} />
    )
  return <MessageCircle aria-hidden className={cn("size-4 shrink-0 text-success", className)} />
}
