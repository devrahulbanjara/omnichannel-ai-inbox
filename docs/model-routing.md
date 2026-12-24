# Models and routing

Code: `apps/api/app/llm/`, `apps/api/app/agent/routing.py`

## Which model answers

| | Small | Large |
|---|---|---|
| Model | `openai/gpt-oss-20b`, low thinking | `openai/gpt-oss-120b`, medium thinking |
| For | one short question | comparing, advice, complaints, orders, long messages, several questions |

`ModelRouter` decides with rules in code: length, number of questions, words such as *compare*, *refund*, *kinna*, and whether an order is being made. **Why not a model that chooses the model?** That would be an extra call before each answer, and a choice nobody can explain. A rule is free, instant and testable. Its reason is stored with each answer. In doubt the rule picks the large model.

If the chosen model fails or its reply is blocked twice, the other one answers. Each model has its own free quota, so this also helps when one is used up.

## The model layer

Everything uses one small interface, `LLM.generate(messages, tools)`. The classes wrap each other like boxes:

```
RetryingLLM( RecordingLLM( OpenAICompatibleLLM ) )
  tries again   writes the log    talks to the provider
```

Each does one thing and does not know the others. Recording is inside retrying, so every attempt is logged.

**Another provider.** Most speak the OpenAI format, so it takes a base URL, a key and a model name in `app/llm/factory.py`. A provider with another format needs one new subclass of `LLM`. The agent does not change.

**Limit.** The rules look for words. A hard question without any of them goes to the small model first.
