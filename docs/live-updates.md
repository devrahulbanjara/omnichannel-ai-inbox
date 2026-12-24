# Live updates

Code: `app/core/events.py`, `app/routers/live.py`, `apps/web/src/lib/queries.ts`

The dashboard keeps a WebSocket open. The server sends only *what* changed (`{"type", "conversation_id"}`), and the dashboard loads the new data from the API. So there is one way to read data, with one set of access rules.

**Across processes.** The worker writes the answer, but the browser is connected to the API. Postgres carries the event between them (`NOTIFY` and `LISTEN`). It is sent only when the transaction commits, so the dashboard never hears about something that was rolled back.

**After a drop.** Events sent while offline are lost. So the dashboard reloads everything when it reconnects, and the server closes all dashboards when it had lost the database itself.

Each connection needs a login, which is checked again every minute, comes only from our own web address, and gets only its own store's events.
