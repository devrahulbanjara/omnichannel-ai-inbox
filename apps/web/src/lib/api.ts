import type { components } from "./api-types"

type Schemas = components["schemas"]
export type ApiOrganization = Schemas["OrganizationRead"]
export type ApiConversation = Schemas["ConversationRead"]
export type ApiMessage = Schemas["MessageRead"]
export type ApiAssigneeType = Schemas["ConversationOwner"]
export type ApiUser = Schemas["UserRead"]
export type ApiNote = Schemas["NoteRead"]
export type ApiFact = Schemas["CustomerFactRead"]
export type ApiOrder = Schemas["OrderRead"]
export type ApiRun = Schemas["AiRunRead"]
export type ApiRunDetail = Schemas["AiRunDetail"]
export type ApiStoreInfo = Schemas["StoreInfoRead"]
export type ApiQuickReply = Schemas["QuickReplyRead"]
export type ApiAnalytics = Schemas["Analytics"]
export type ApiAuditEntry = Schemas["AuditEntryRead"]
export type ApiSameCustomer = Schemas["SameCustomerRead"]
type ApiErrorBody = Schemas["ErrorBody"]

// Inlined into the browser bundle at build time (NEXT_PUBLIC_ prefix).
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
export const LIVE_URL = `${API_URL.replace(/^http/, "ws")}/live`

// Any failed API call. Carries the API's error body and the request ID for log lookups.
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: ApiErrorBody,
    readonly requestId: string | null,
  ) {
    super(body.message)
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // The session cookie belongs to the API's origin, so the browser must be told to send it.
  const response = await fetch(`${API_URL}${path}`, { ...init, credentials: "include" })
  if (!response.ok) {
    const fallback: ApiErrorBody = { code: "unknown_error", message: `Request failed (${response.status})` }
    const body = await response.json().catch(() => null)
    throw new ApiError(response.status, body?.error ?? fallback, response.headers.get("X-Request-ID"))
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

export const get = <T>(path: string) => request<T>(path)

export const send = <T>(method: "POST" | "PUT" | "DELETE", path: string, body?: unknown, headers?: HeadersInit) =>
  request<T>(path, {
    method,
    headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
