"use client"

import { useState } from "react"
import { Tile } from "@/components/ui/surface"
import { Tag, type Tone } from "@/components/ui/tag"
import type { ApiRun } from "@/lib/api"
import { words } from "@/lib/channels"
import { formatTime } from "@/lib/from-api"
import { useRun, useRuns } from "@/lib/queries"

const OUTCOME_TONE: Record<ApiRun["outcome"], Tone> = {
  answered: "success",
  shortcut: "info",
  handed_off: "warning",
  dropped: "neutral",
}

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`

// The invocation log: every model call, tool call and guardrail check behind each answer.
export function AiRuns({ conversationId }: { conversationId: string }) {
  const { data: runs = [], isPending } = useRuns(conversationId, true)
  const [openId, setOpenId] = useState<string>()

  return (
    <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-4">
      {!isPending && runs.length === 0 && (
        <p className="p-6 text-center text-sm text-muted-foreground">The AI has not worked on this conversation yet</p>
      )}
      {runs.map((run) => {
        const open = run.id === openId
        return (
          <Tile key={run.id} className="space-y-2">
            <button
              className="flex w-full flex-wrap items-center gap-2 text-left"
              aria-expanded={open}
              onClick={() => setOpenId(open ? undefined : run.id)}
            >
              <Tag tone={OUTCOME_TONE[run.outcome]}>{words(run.outcome)}</Tag>
              {run.handoff_reason && <Tag tone="danger">{words(run.handoff_reason)}</Tag>}
              {run.route && <Tag tone="brand">{words(run.route)} model</Tag>}
              <span className="text-meta ml-auto tabular-nums">
                {(run.input_tokens + run.output_tokens).toLocaleString()} tokens · {seconds(run.duration_ms)} ·{" "}
                {formatTime(run.created_at)}
              </span>
            </button>
            {open && <RunDetail runId={run.id} />}
          </Tile>
        )
      })}
    </div>
  )
}

function RunDetail({ runId }: { runId: string }) {
  const { data: run } = useRun(runId)
  if (!run) return null

  return (
    <div className="space-y-2 border-t pt-2 text-xs">
      <p className="text-muted-foreground">
        {run.route_reason && <>Why this model: {words(run.route_reason)} · </>}
        Prompt version {run.prompt_version} · Request ID {run.request_id}
      </p>
      {Object.keys(run.context_tokens).length > 0 && (
        <p className="flex flex-wrap gap-1.5">
          {Object.entries(run.context_tokens).map(([part, tokens]) => (
            <Tag key={part}>
              {words(part)}: {tokens} tokens
            </Tag>
          ))}
        </p>
      )}
      {run.steps.map((step) => (
        <details key={step.position} className="rounded-md border px-2 py-1.5">
          <summary className="cursor-pointer">
            <span className="font-medium">
              {step.position}. {words(step.kind)}
            </span>{" "}
            {step.name}
            <span className="ml-1 text-muted-foreground tabular-nums">
              · {seconds(step.duration_ms)}
              {step.input_tokens > 0 && ` · ${step.input_tokens} in, ${step.output_tokens} out`}
            </span>
            {step.error && <span className="ml-1 text-destructive">· {step.error}</span>}
          </summary>
          <Json title="Request" value={step.request} />
          <Json title="Response" value={step.response} />
        </details>
      ))}
    </div>
  )
}

function Json({ title, value }: { title: string; value: unknown }) {
  if (value === null || value === undefined) return null
  return (
    <div className="mt-2">
      <p className="text-meta">{title}</p>
      <pre className="max-h-72 overflow-auto rounded-md bg-muted p-2 whitespace-pre-wrap">
        {JSON.stringify(value, null, 2)}
      </pre>
    </div>
  )
}
