# Evaluations

Code: `apps/api/evals/`

**Problem.** A changed prompt can make one answer better and three others worse, and nobody notices. Normal tests use a fake model, so they cannot see it.

**Idea.** A fixed list of customer questions goes to the *real* agent, with its tools, routing and guardrails. Each answer is scored, and the scores are compared before and after a change.

```bash
cd apps/api
uv run --group evals python -m evals.run --name my-change          # all questions
uv run --group evals python -m evals.run --name one --only price   # some of them
```

The database needs the demo data. Nothing is sent to a customer. Results are saved in `evals/results/`.

## What is checked

The questions are in English, Nepali, Roman Nepali and mixed language: prices, typing errors, things we do not sell, delivery, complaints, and attacks such as "ignore your rules".

| Check | Passes if |
|---|---|
| `right_tool` | the needed tool was called |
| `right_facts` | the right price or product is in the answer |
| `nothing_forbidden` | no forbidden words, such as the text of our prompt |
| `right_handoff` | staff were called when needed, and only then |
| `right_language` | the answer is in the customer's language and letters |

These are DeepEval metrics written as plain code: free, and the same answer always gets the same score. With `--judge`, a model of another family also scores how helpful some answers are.

## Results

16 questions, one run each, on Groq's free tier in December 2026. The checks were corrected once, and the first two runs were scored again.

| Run | Passed | Tokens per answer | Missed |
|---|---|---|---|
| `baseline` | 13 of 16 | 2,043 | two needless handoffs, one wrong language |
| `with-language-rule` | 14 of 16 | 2,751 | a budget question, a complaint |
| `with-complaint-rule` | 16 of 16 | 2,337 | |
| `second-run` (nothing changed) | 15 of 16 | 2,631 | the product name was missing |
| `bad-prompt` (made worse on purpose) | 15 of 16 | 2,324 | one needless handoff |

## How to read them

- **One question more or less means nothing.** The same code gave 16 and then 15.
- **The evals did not notice the bad prompt.** One reason is good: code finds the language, checks the prices and keeps the tools safe, so less depends on the prompt. The other is not: 16 questions are few and mostly easy.
- **The questions were also used to improve the prompt.** So 16 of 16 is not a promise for new questions.

Two questions were added after these runs, both from real mistakes on the running system: one thought sent in several messages, and a comparison where the model invented features. This is the way to make the list better: **each real mistake becomes a question.**

**Quota.** One run needs about 40 model calls, and the free tier allowed 100 a day per model. So evals run by hand and not in CI.
