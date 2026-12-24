# Simulated apps and wallet

Code: `apps/rahulcoolgram`

Real Instagram, WhatsApp and wallets need reviews, business papers and money. These copies need nothing and can do something the real ones cannot: fail when we want.

| | Plays | Open |
|---|---|---|
| RahulCoolGram | Instagram messages | http://localhost:8100 |
| RahulChat | WhatsApp: phone numbers, 24-hour rule, buttons, templates | http://localhost:8100/rahulchat |
| FoneDey | A wallet with a payment page and a callback | from the link in the chat |

**Like the real ones:** signed webhooks, webhooks sent again until accepted, read receipts, idempotency keys, a callback that is only a hint.

**Failure switches** (`PUT /api/faults`): be down for N messages, answer 429, save a message but lose the answer, send each webhook twice.

**The border is respected.** Our system uses only the web interfaces of the simulators and never their database. That is why a real channel would be a new adapter, not a new design.

**Not simulated:** pictures from customers, voice, deleted messages, group chats, the approval process for templates.
