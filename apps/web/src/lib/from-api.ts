import type { ApiConversation, ApiMessage } from "./api"
import type { ChannelType, Conversation, Message } from "./types"

// Today: "10:41". Earlier days: "26 Oct".
export function formatTime(iso: string) {
  const date = new Date(iso)
  const isToday = date.toDateString() === new Date().toDateString()
  return isToday
    ? date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("en-GB", { day: "numeric", month: "short" })
}

export function conversationFromApi(api: ApiConversation): Conversation {
  return {
    id: api.id,
    customer: { name: api.customer_name, phone: api.customer_phone ?? undefined },
    channel: api.channel as ChannelType,
    owner: api.owner,
    assignedUserId: api.assigned_user_id ?? undefined,
    handoffReason: api.handoff_reason ?? undefined,
    resolved: api.status === "resolved",
    replyWindowOpen: api.reply_window_open,
    labels: api.labels,
    summary: api.staff_summary ?? undefined,
    unread: api.unread_count,
    lastAt: formatTime(api.last_message_at),
    lastMessageText: api.last_message_text ?? "",
  }
}

export function messageFromApi(api: ApiMessage): Message {
  return {
    id: api.id,
    sender: api.sender_type,
    senderId: api.sent_by_user_id ?? undefined,
    text: api.text,
    cards: api.cards ?? [],
    at: formatTime(api.created_at),
    status: api.delivery_status ?? undefined,
    error: api.error ?? undefined,
  }
}
