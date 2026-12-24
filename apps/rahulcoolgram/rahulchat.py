"""RahulChat: a second messaging app, like WhatsApp.

Different from RahulCoolGram on purpose: customers are phone numbers, the JSON looks different, and
24 hours after the customer's last message only an approved template can be sent.
"""

import hmac
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import db
from settings import settings

router = APIRouter(prefix="/rahulchat")
PAGE = Path(__file__).parent / "static" / "rahulchat.html"
CONTACTS = {"9841000001": "Sujan M.", "9851000002": "Mina Rai"}
TEMPLATES = {"follow_up"}
REPLY_WINDOW = timedelta(hours=24)


class CustomerText(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    button: str | None = Field(None, max_length=200)


class OutgoingMessage(BaseModel):
    to: str
    body: str = Field(min_length=1, max_length=1000)
    template: str | None = None
    actions: list[dict] = Field(default=[], max_length=3)
    products: list[dict] = Field(default=[], max_length=5)


@router.get("", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(PAGE)


@router.get("/api/contacts")
def list_contacts() -> dict[str, str]:
    return CONTACTS


@router.get("/api/chats/{phone}")
def list_messages(phone: str) -> list[dict]:
    require_contact(phone)
    return db.list_messages(settings.database_path, phone)


@router.post("/api/chats/{phone}", status_code=201)
def customer_sends(phone: str, body: CustomerText) -> dict:
    require_contact(phone)
    message = db.new_message(phone, "customer", body.text)
    event = {
        "object": "rahulchat",
        "entry": {
            "from": phone,
            "profile": {"name": CONTACTS[phone]},
            "msg": {"id": message["id"], "body": body.text, "button": body.button},
        },
    }
    with db.connect(settings.database_path) as conn:
        db.insert_message(conn, message)
        db.insert_event(conn, "rahulchat", phone, event)
    return message


@router.post("/v1/send")
def store_sends(
    body: OutgoingMessage,
    authorization: Annotated[str, Header()] = "",
    idempotency_key: Annotated[str | None, Header(max_length=200)] = None,
) -> dict:
    expected = f"Bearer {settings.rahulcoolgram_api_key}"
    if not hmac.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Wrong token")
    require_contact(body.to)
    if body.template is None and not window_is_open(body.to):
        raise HTTPException(status_code=403, detail="Reply window closed: use a template")
    if body.template is not None and body.template not in TEMPLATES:
        raise HTTPException(status_code=422, detail="Unknown template")
    message = db.add_store_message(
        settings.database_path, body.to, body.body, idempotency_key, body.actions, body.products
    )
    return {"messages": [{"id": message["id"]}]}


def window_is_open(phone: str) -> bool:
    for message in reversed(db.list_messages(settings.database_path, phone)):
        if message["sender"] == "customer":
            sent_at = datetime.fromisoformat(message["sent_at"])
            return datetime.now(UTC) - sent_at < REPLY_WINDOW
    return False


def require_contact(phone: str) -> None:
    if phone not in CONTACTS:
        raise HTTPException(status_code=404, detail="Unknown phone number")
