# Handoff to staff

**Rule.** A chat has exactly one owner: the AI or staff. Only the owner can send. So the two never talk over each other.

| Reason | When |
|---|---|
| `customer_asked` | The customer wants a person |
| `complaint`, `refund` | Something bought is broken, wrong, late or unwanted |
| `cannot_answer` | The store's data has no answer |
| `reply_blocked` | [Guardrails](guardrail.md) stopped the reply on every model |
| `too_many_messages` | [Rate limit](rate-limit.md) |
| `ai_unavailable` | No model works |
| `payment_problem` | Something does not fit with the money |

The customer always gets a message, in English and Roman Nepali, that a person will reply. The chat appears under *Needs staff* with the reason and a short summary, so nobody has to ask the customer again.

**If staff take over while the AI is thinking,** or the customer writes again, the finished AI reply is dropped. A new message gets one answer to everything that waits. The owner is checked again, with a lock, in the same transaction that saves the reply.

**The question is not forgotten.** After `ai_unavailable`, `reply_blocked` or `too_many_messages`, the customer's message still waits. *Hand to AI* makes the AI answer it, and *Suggest a reply* writes a draft for it.

**For staff:** assign a chat to a person, labels, notes, quick replies, *Suggest a reply* (the AI writes a draft; nothing is sent, and it cannot make an offer or save a fact), *Hand to AI*, *Resolved*. The store owner can switch off the AI for the whole store in Settings.

**The 24-hour rule.** RahulChat, like WhatsApp, allows free text only for 24 hours after the customer's last message. After that the dashboard offers only an approved follow-up message.
