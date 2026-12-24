# Memory

**Short-term: this chat.** The model sees the recent messages. When they pass about 1,500 tokens, the older ones become a summary of at most 80 words, and only the newer ones stay as they are. The original messages are never deleted. The summary is written after the answer is sent, so the customer does not wait for it.
Code: `app/services/summary.py`

**Long-term: this person.** The model may save a fact with the tool `remember_customer`. Only five kinds exist: city, clothing size, shoe size, favourite color, interest. There is one value per kind, and the newest wins.
Code: `app/services/customer_memory.py`

**Why so strict?** Free-form memory grows, contradicts itself and collects private data. With fixed kinds you know exactly what can be in it.

**Privacy**

- Phone numbers, emails and long numbers are refused in code.
- Each fact points to the message it came from.
- Staff see the facts beside the chat and can delete each one.
- Facts belong to one customer of one store.

**One person, two apps.** If two customers have the same phone number, the dashboard asks staff "Same person?". Code never joins them alone: phones are shared in families, and joining shows one person's orders to the other. Two accounts in the same app are never offered: a reply would not know which one to go to.
