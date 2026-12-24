"""SQLite storage: customers, their messages with the store, and events for the omnichannel API."""

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

STORE_NAME = "Himal Luggage Co."

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id        TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    username  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id           TEXT PRIMARY KEY,
    customer_id  TEXT NOT NULL REFERENCES customers(id),
    sender       TEXT NOT NULL CHECK (sender IN ('customer', 'store')),
    text         TEXT NOT NULL,
    sent_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS seen_messages (
    message_id  TEXT PRIMARY KEY REFERENCES messages(id)
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    key         TEXT PRIMARY KEY,
    message_id  TEXT NOT NULL REFERENCES messages(id)
);

CREATE TABLE IF NOT EXISTS message_buttons (
    message_id  TEXT PRIMARY KEY REFERENCES messages(id),
    buttons     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS message_cards (
    message_id  TEXT PRIMARY KEY REFERENCES messages(id),
    cards       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id           TEXT PRIMARY KEY,
    reference    TEXT NOT NULL UNIQUE,
    amount       INTEGER NOT NULL,
    description  TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS events (
    id           TEXT PRIMARY KEY,
    receiver     TEXT NOT NULL,  -- rahulcoolgram, rahulchat or wallet: which webhook gets it
    customer_id  TEXT NOT NULL,
    body         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'waiting',
    attempts     INTEGER NOT NULL DEFAULT 0,
    next_try_at  REAL NOT NULL
);
"""

PERSONAS = [
    ("sujan", "Sujan Maharjan", "sujan.mhj"),
    ("anisha", "Anisha Karki", "anisha.k"),
    ("bikash", "Bikash Thapa", "bikash_thapa"),
    ("srijana", "Srijana Shrestha", "srijana.shr"),
    ("prabin", "Prabin Gurung", "prabin.grg"),
]


@contextmanager
def connect(path: str) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit if everything worked, and always close it."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(path: str) -> None:
    """Create the tables and add the demo customers if they are missing."""
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT OR IGNORE INTO customers (id, name, username) VALUES (?, ?, ?)", PERSONAS
        )


def list_customers(path: str) -> list[dict]:
    with connect(path) as conn:
        rows = conn.execute("SELECT * FROM customers ORDER BY rowid").fetchall()
    result = []
    for row in rows:
        result.append(dict(row))
    return result


def get_customer(path: str, customer_id: str) -> dict | None:
    with connect(path) as conn:
        row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    return dict(row) if row else None


def list_messages(path: str, customer_id: str) -> list[dict]:
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT messages.*, buttons, cards FROM messages "
            "LEFT JOIN message_buttons ON message_buttons.message_id = id "
            "LEFT JOIN message_cards ON message_cards.message_id = id "
            "WHERE customer_id = ? ORDER BY sent_at, messages.rowid",
            (customer_id,),
        ).fetchall()
    result = []
    for row in rows:
        message = dict(row)
        message["buttons"] = json.loads(row["buttons"]) if row["buttons"] else []
        message["cards"] = json.loads(row["cards"]) if row["cards"] else []
        result.append(message)
    return result


def add_customer_message(path: str, customer: dict, text: str, payload: str | None = None) -> dict:
    """Save the message and its event together, so neither exists without the other."""
    message = new_message(customer["id"], "customer", text)
    event = {
        "type": "message",
        "message_id": message["id"],
        "customer": {
            "id": customer["id"],
            "name": customer["name"],
            "username": customer["username"],
        },
        "text": text,
        "payload": payload,
        "sent_at": message["sent_at"],
    }
    with connect(path) as conn:
        insert_message(conn, message)
        insert_event(conn, "rahulcoolgram", customer["id"], event)
    return message


def add_store_message(
    path: str,
    customer_id: str,
    text: str,
    idempotency_key: str | None,
    buttons: list[dict] | None = None,
    cards: list[dict] | None = None,
) -> dict:
    """A key that was used before returns the first message."""
    message = new_message(customer_id, "store", text)
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")  # two requests with one key wait for each other
        if idempotency_key is not None:
            row = conn.execute(
                "SELECT messages.* FROM messages JOIN idempotency_keys ON message_id = id "
                "WHERE key = ?",
                (idempotency_key,),
            ).fetchone()
            if row:
                return dict(row)
        insert_message(conn, message)
        if idempotency_key is not None:
            conn.execute(
                "INSERT INTO idempotency_keys VALUES (?, ?)", (idempotency_key, message["id"])
            )
        if buttons:
            conn.execute(
                "INSERT INTO message_buttons VALUES (?, ?)", (message["id"], json.dumps(buttons))
            )
        if cards:
            conn.execute(
                "INSERT INTO message_cards VALUES (?, ?)", (message["id"], json.dumps(cards))
            )
    return message


def mark_seen(path: str, customer_id: str) -> int:
    """The customer has seen every store message. Returns how many were new to them."""
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT id FROM messages WHERE customer_id = ? AND sender = 'store' "
            "AND id NOT IN (SELECT message_id FROM seen_messages)",
            (customer_id,),
        ).fetchall()
        message_ids = []
        for row in rows:
            message_ids.append(row["id"])
            conn.execute("INSERT INTO seen_messages VALUES (?)", (row["id"],))
        if message_ids:
            insert_event(
                conn, "rahulcoolgram", customer_id, {"type": "read", "message_ids": message_ids}
            )
    return len(message_ids)


def due_events(path: str) -> list[dict]:
    """The oldest waiting event of each customer, if its next try is due."""
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE next_try_at <= ? AND rowid IN "
            "(SELECT min(rowid) FROM events WHERE status = 'waiting' "
            "GROUP BY receiver, customer_id)",
            (time.time(),),
        ).fetchall()
    result = []
    for row in rows:
        result.append(dict(row))
    return result


def finish_event(path: str, event_id: str, status: str) -> None:
    with connect(path) as conn:
        conn.execute("UPDATE events SET status = ? WHERE id = ?", (status, event_id))


def retry_event_later(path: str, event_id: str, attempts: int, next_try_at: float) -> None:
    with connect(path) as conn:
        conn.execute(
            "UPDATE events SET attempts = ?, next_try_at = ? WHERE id = ?",
            (attempts, next_try_at, event_id),
        )


def new_message(customer_id: str, sender: str, text: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "customer_id": customer_id,
        "sender": sender,
        "text": text,
        "sent_at": datetime.now(UTC).isoformat(),
    }


def insert_message(conn: sqlite3.Connection, message: dict) -> None:
    conn.execute(
        "INSERT INTO messages (id, customer_id, sender, text, sent_at) "
        "VALUES (:id, :customer_id, :sender, :text, :sent_at)",
        message,
    )


def insert_event(conn: sqlite3.Connection, receiver: str, customer_id: str, body: dict) -> None:
    event_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO events (id, receiver, customer_id, body, next_try_at) VALUES (?, ?, ?, ?, ?)",
        (event_id, receiver, customer_id, json.dumps({"event_id": event_id, **body}), time.time()),
    )


def add_payment(path: str, reference: str, amount: int, description: str) -> dict:
    """The same reference returns the first payment."""
    with connect(path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO payments (id, reference, amount, description) "
            "VALUES (?, ?, ?, ?)",
            (f"pay_{uuid.uuid4().hex[:12]}", reference, amount, description),
        )
        row = conn.execute("SELECT * FROM payments WHERE reference = ?", (reference,)).fetchone()
    return dict(row)


def get_payment(path: str, payment_id: str) -> dict | None:
    with connect(path) as conn:
        row = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    return dict(row) if row else None


def finish_payment(path: str, payment_id: str, status: str) -> None:
    """Only a pending payment changes. The store is told through its webhook."""
    with connect(path) as conn:
        changed = conn.execute(
            "UPDATE payments SET status = ? WHERE id = ? AND status = 'pending'",
            (status, payment_id),
        )
        if changed.rowcount:
            insert_event(conn, "wallet", payment_id, {"payment_id": payment_id, "status": status})
