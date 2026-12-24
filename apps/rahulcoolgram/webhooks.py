"""Sends events to the omnichannel API: signed, and repeated until it answers with 2xx."""

import asyncio
import hashlib
import hmac
import logging
import time

import httpx

import db
from faults import faults
from settings import settings

log = logging.getLogger("rahulcoolgram")

MAX_ATTEMPTS = 100
LONGEST_WAIT_SECONDS = 60


async def send_events_forever() -> None:
    while True:
        try:
            await send_due_events()
        except Exception:
            log.exception("Sending events failed")
        await asyncio.sleep(settings.webhook_poll_seconds)


async def send_due_events() -> None:
    """One try for every event that is due. Events of one customer go out in order."""
    for event in db.due_events(settings.database_path):
        accepted = await send_event(event)
        if accepted and faults.duplicate_webhooks:
            await send_event(event)

        attempts = event["attempts"] + 1
        if accepted:
            db.finish_event(settings.database_path, event["id"], "delivered")
        elif attempts >= MAX_ATTEMPTS:
            log.error("Giving up on event %s", event["id"])
            db.finish_event(settings.database_path, event["id"], "failed")
        else:
            wait = min(2 ** (attempts - 1), LONGEST_WAIT_SECONDS)
            db.retry_event_later(settings.database_path, event["id"], attempts, time.time() + wait)


async def send_event(event: dict) -> bool:
    url, secret = receiver_of(event)
    body = event["body"].encode()
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-RahulCoolGram-Timestamp": timestamp,
        "X-RahulCoolGram-Signature": sign(secret, timestamp, body),
    }
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.post(url, content=body, headers=headers)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("Event %s not accepted: %s", event["id"], exc)
        return False
    return True


def receiver_of(event: dict) -> tuple[str, str]:
    """Where the event goes, and the secret that signs it."""
    if event["receiver"] == "wallet":
        return settings.wallet_webhook_url, settings.wallet_webhook_secret
    if event["receiver"] == "rahulchat":
        return settings.rahulchat_webhook_url, settings.rahulcoolgram_webhook_secret
    return settings.omnichannel_webhook_url, settings.rahulcoolgram_webhook_secret


def sign(secret: str, timestamp: str, body: bytes) -> str:
    signed_content = timestamp.encode() + b"." + body
    return "sha256=" + hmac.new(secret.encode(), signed_content, hashlib.sha256).hexdigest()
