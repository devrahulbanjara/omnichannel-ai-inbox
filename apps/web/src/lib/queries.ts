import { useEffect } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  ApiError,
  type ApiAnalytics,
  type ApiAssigneeType,
  type ApiAuditEntry,
  type ApiConversation,
  type ApiFact,
  type ApiMessage,
  type ApiNote,
  type ApiOrder,
  type ApiOrganization,
  type ApiQuickReply,
  type ApiRun,
  type ApiRunDetail,
  type ApiSameCustomer,
  type ApiStoreInfo,
  type ApiUser,
  get,
  LIVE_URL,
  send,
} from "./api"
import { conversationFromApi, messageFromApi } from "./from-api"

const RECONNECT_DELAY_MS = 2000

const toConversations = (rows: ApiConversation[]) => rows.map(conversationFromApi)
const toMessages = (rows: ApiMessage[]) => rows.map(messageFromApi)

// Every list has its API path as the cache key, so a live event can reload "all paths of this chat".
const usePath = <T,>(path: string, enabled = true) =>
  useQuery({ queryKey: [path], queryFn: () => get<T>(path), enabled })

const chat = (conversationId: string) => `/conversations/${conversationId}`

export const useMe = () => useQuery({ queryKey: ["/auth/me"], queryFn: () => get<ApiUser>("/auth/me"), retry: false })
export const useTeam = () => usePath<ApiUser[]>("/team")
export const useOrganization = () => usePath<ApiOrganization>("/organization")
export const useQuickReplies = () => usePath<ApiQuickReply[]>("/organization/quick-replies")
export const useStoreInfo = () => usePath<ApiStoreInfo[]>("/organization/info")
export const useAuditLog = (enabled: boolean) => usePath<ApiAuditEntry[]>("/audit-log", enabled)
export const useAnalytics = (days: number) => usePath<ApiAnalytics>(`/analytics?days=${days}`)
export const useOrders = () => usePath<ApiOrder[]>("/orders")
export const useNotes = (id: string) => usePath<ApiNote[]>(`${chat(id)}/notes`)
export const useFacts = (id: string) => usePath<ApiFact[]>(`${chat(id)}/customer-facts`)
export const useCustomerOrders = (id: string) => usePath<ApiOrder[]>(`${chat(id)}/orders`)
export const useSameCustomer = (id: string) => usePath<ApiSameCustomer[]>(`${chat(id)}/same-customer`)
export const useRuns = (id: string, enabled: boolean) => usePath<ApiRun[]>(`${chat(id)}/ai-runs`, enabled)
export const useRun = (runId: string | undefined) => usePath<ApiRunDetail>(`/ai-runs/${runId}`, runId !== undefined)

export const useConversations = () =>
  useQuery({
    queryKey: ["/conversations"],
    queryFn: () => get<ApiConversation[]>("/conversations"),
    select: toConversations,
  })

export const useMessages = (id: string) =>
  useQuery({
    queryKey: [`${chat(id)}/messages`],
    queryFn: () => get<ApiMessage[]>(`${chat(id)}/messages`),
    select: toMessages,
  })

// Changes something through the API, then reloads what is on screen.
export function useChange<Input, Output = unknown>(change: (input: Input) => Promise<Output>) {
  const queryClient = useQueryClient()
  return useMutation({ mutationFn: change, onSettled: () => queryClient.invalidateQueries() })
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; password: string }) => send<ApiUser>("POST", "/auth/login", body),
    onSuccess: (user) => {
      // After an expired session, data of the previous user can still be in memory.
      queryClient.removeQueries({ predicate: ({ queryKey: [path] }) => path !== "/auth/me" })
      queryClient.setQueryData(["/auth/me"], user)
    },
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => send("POST", "/auth/logout"),
    // Nothing of this user may stay in memory for the next one.
    onSuccess: () => queryClient.resetQueries(),
  })
}

export const useSetOwner = (id: string) =>
  useChange((owner: ApiAssigneeType) => send("PUT", `${chat(id)}/owner`, { owner }))

export const useMarkRead = () => useChange((id: string) => send("POST", `${chat(id)}/read`))

type NewReply = { text: string; idempotencyKey: string }

export function useSendReply(id: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ text, idempotencyKey }: NewReply) =>
      send("POST", `${chat(id)}/messages`, { text }, { "Idempotency-Key": idempotencyKey }),
    // Retry only when the API was unreachable. A retry reuses the same idempotency key,
    // so the API saves the reply once even if the first attempt did reach it.
    retry: (failureCount, error) => !(error instanceof ApiError) && failureCount < 2,
    onSettled: () => queryClient.invalidateQueries(),
  })
}

type LiveEvent = { type: string; conversation_id: string }

// Keeps a WebSocket open to the API and reloads whatever an event says has changed.
// Reconnects after a drop and then reloads everything, because events sent while offline are lost.
export function useLiveUpdates() {
  const queryClient = useQueryClient()

  useEffect(() => {
    let socket: WebSocket | undefined
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined
    let stopped = false

    const connect = () => {
      socket = new WebSocket(LIVE_URL)
      socket.onopen = () => queryClient.invalidateQueries()
      socket.onmessage = (message) => {
        const event: LiveEvent = JSON.parse(message.data)
        queryClient.invalidateQueries({
          predicate: ({ queryKey: [path] }) =>
            typeof path === "string" &&
            (path === "/conversations" || path === "/orders" || path.startsWith(chat(event.conversation_id))),
        })
      }
      socket.onclose = () => {
        if (!stopped) reconnectTimer = setTimeout(connect, RECONNECT_DELAY_MS)
      }
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(reconnectTimer)
      socket?.close()
    }
  }, [queryClient])
}
