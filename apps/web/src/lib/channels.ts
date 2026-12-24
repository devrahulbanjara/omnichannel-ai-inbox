import type { ChannelType } from "./types"

export const CHANNEL_LABEL: Record<ChannelType, string> = {
  rahulcoolgram: "RahulCoolGram",
  rahulchat: "RahulChat",
}

export const CHANNEL_TYPES = Object.keys(CHANNEL_LABEL) as ChannelType[]

export const npr = (n: number) => `Rs ${n.toLocaleString("en-IN")}`

// "payment_problem" -> "Payment problem"
export const words = (code: string) => {
  const text = code.replaceAll("_", " ")
  return text[0].toUpperCase() + text.slice(1)
}

export const initials = (name: string) =>
  name
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase()
