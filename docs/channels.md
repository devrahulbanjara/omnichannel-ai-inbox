# Webhooks and channels

Code: `app/channels/`, `app/routers/webhooks.py`, `app/services/webhook.py`

**In.** A chat app calls our webhook for each message. The API checks it, saves it and answers. It does not wait for the AI, because slow webhooks are sent again.

1. **Is it real?** The app signs the body and the time with a shared secret (HMAC-SHA256). A wrong signature, or one older than 5 minutes, gets 401.
2. **Is it new?** The `event_id` is unique. A repeat is answered with `duplicate` and changes nothing.
3. **Save.** Event, message, live event and job, in one transaction. If anything fails, nothing is saved and the app sends it again.

**Out.** A `ChannelAdapter` sends text, buttons, product cards or a template. The rest of the system does not know which app it is.

| | RahulCoolGram (like Instagram) | RahulChat (like WhatsApp) |
|---|---|---|
| Customer is | a user name | a phone number |
| Free text | always | 24 hours after the customer's last message |
| Webhook and send format | its own | its own, on purpose different |

**Add a channel.** One adapter subclass, one webhook route with its body, a value in `ChannelType` with a migration, and one line in `registry.py`. The agent, orders and dashboard logic stay the same; the dashboard needs a name and an icon.
