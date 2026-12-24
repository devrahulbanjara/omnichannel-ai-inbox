# AI log, tracing, logging and errors

Four tools for four questions.

| Question | Look at |
|---|---|
| Why did the AI say this to this customer? | **AI log**, in the dashboard |
| How do prompts and models behave over many chats? | **Traces**, in Langfuse |
| What happened on the server at 10:41? | **Logs** |
| What went wrong with this request? | **The error and its request ID** |

## AI log

Code: `app/llm/recording.py`, `app/services/ai_run.py`

Like model invocation logging in Amazon Bedrock, but in our own database. One **run** is one answer: outcome, chosen model and why, prompt version, tokens, time. Its **steps** hold each model call with request and response, each tool call with arguments and result, and each blocked draft.

In the dashboard, open a chat and press *What the AI did*.

- Phone numbers and emails are hidden before saving.
- After 30 days (`AI_LOG_DAYS`) the texts are deleted and the numbers stay.
- `AI_LOG_CONTENT=false` never stores the texts.

## Traces

Code: `app/llm/tracing.py`. Langfuse shows each answer as a tree of calls. Its `mask` function hides phone numbers and emails before anything leaves our server. Without keys, tracing is off and everything else works.

## Logs and the request ID

Each request gets an ID. It is on each log line, in the `X-Request-ID` header, in the jobs the request starts, and in the AI run. So one search finds the webhook, the answer and the delivery, even though they ran in two processes. `LOG_JSON=true` writes one JSON object per line.

## Errors

Each error has the same shape: `{"error": {"code", "message"}}`. Services raise classes such as `NotFoundError`; one handler turns them into HTTP. An unexpected error is logged with its full trace, and the caller only sees "Something went wrong on our side".
