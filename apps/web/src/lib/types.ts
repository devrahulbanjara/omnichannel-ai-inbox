import type { ApiAssigneeType, ApiConversation, ApiMessage } from "./api"

export type ChannelType = "rahulcoolgram" | "rahulchat"

export type Message = {
  id: string
  sender: "customer" | "ai" | "staff"
  senderId?: string
  text: string
  cards: { title: string; price: string; image_url: string }[]
  at: string
  status?: NonNullable<ApiMessage["delivery_status"]>
  error?: string
}

export type Conversation = {
  id: string
  customer: { name: string; phone?: string }
  channel: ChannelType
  owner: ApiAssigneeType
  assignedUserId?: string
  handoffReason?: NonNullable<ApiConversation["handoff_reason"]>
  resolved: boolean
  replyWindowOpen: boolean
  labels: string[]
  summary?: string
  unread: number
  lastAt: string
  lastMessageText: string
}
