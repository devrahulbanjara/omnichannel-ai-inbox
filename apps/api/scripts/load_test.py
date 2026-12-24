"""Sends many customer messages at once and measures how fast webhooks are accepted and handled.

Run it against a throwaway stack with the AI switched off (`UPDATE organizations SET ai_enabled =
false`): it writes real rows. `uv run python -m scripts.load_test --api http://localhost:8000`
"""

import argparse
import asyncio
import json
import statistics
import time
import uuid

import httpx
from sqlalchemy import text

from app.channels.signature import sign
from app.core.config import settings
from app.core.database import SessionLocal

WAITING = text(
    "SELECT count(*) FROM procrastinate_jobs WHERE task_name = 'answer_customer' "
    "AND status IN ('todo', 'doing')"
)


async def send_one(client: httpx.AsyncClient, number: int, gate: asyncio.Semaphore) -> float:
    event_id = uuid.uuid4().hex
    event = {
        "object": "rahulchat",
        "event_id": event_id,
        "entry": {
            "from": f"98{number % 100:08d}",
            "profile": {"name": f"Load {number % 100}"},
            "msg": {"id": event_id, "body": "hello"},
        },
    }
    body = json.dumps(event).encode()
    timestamp = str(int(time.time()))
    signature = sign(settings.rahulcoolgram_webhook_secret, timestamp, body)
    headers = {
        "Content-Type": "application/json",
        "X-RahulCoolGram-Timestamp": timestamp,
        "X-RahulCoolGram-Signature": signature,
    }
    async with gate:
        started = time.perf_counter()
        response = await client.post("/webhooks/rahulchat", content=body, headers=headers)
        response.raise_for_status()
        return time.perf_counter() - started


async def main(api: str, messages: int, at_once: int) -> None:
    gate = asyncio.Semaphore(at_once)
    started = time.perf_counter()
    async with httpx.AsyncClient(base_url=api, timeout=30) as client:
        tasks = []
        for number in range(messages):
            tasks.append(send_one(client, number, gate))
        seconds = await asyncio.gather(*tasks)
    accepted_in = time.perf_counter() - started

    async with SessionLocal() as session:
        while await session.scalar(WAITING):
            await asyncio.sleep(0.2)
    handled_in = time.perf_counter() - started

    percentiles = statistics.quantiles(seconds, n=100)
    print(f"{messages} webhooks, {at_once} at once: {messages / accepted_in:.0f} per second")
    print(f"accepted: p50 {percentiles[49] * 1000:.0f} ms, p95 {percentiles[94] * 1000:.0f} ms")
    print(f"all jobs handled after {handled_in:.1f} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--messages", type=int, default=1000)
    parser.add_argument("--at-once", type=int, default=20)
    arguments = parser.parse_args()
    asyncio.run(main(arguments.api, arguments.messages, arguments.at_once))
