"""RahulCoolGram: a simple Instagram-DM clone.

Customers chat with one store (Himal Luggage Co.). Every customer message becomes an event for our
omnichannel API; the API replies by calling POST /api/store/messages.
"""

import asyncio
import hmac
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
import rahulchat
import wallet
from faults import Faults, faults, set_faults
from settings import settings
from webhooks import send_events_forever

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db(settings.database_path)
    sender = asyncio.create_task(send_events_forever())
    yield
    sender.cancel()


app = FastAPI(title="RahulCoolGram", lifespan=lifespan)
app.include_router(rahulchat.router)
app.include_router(wallet.router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class NewCustomerMessage(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    payload: str | None = Field(None, max_length=200)  # of the button the customer tapped


class Button(BaseModel):
    title: str = Field(min_length=1, max_length=30)
    payload: str = Field(min_length=1, max_length=200)


class Card(BaseModel):
    """A product with its photo."""

    title: str = Field(min_length=1, max_length=100)
    price: str = Field(max_length=50)
    image_url: str = Field(pattern="^https?://", max_length=500)


class NewStoreMessage(BaseModel):
    customer_id: str
    text: str = Field(min_length=1, max_length=1000)
    buttons: list[Button] = Field(default=[], max_length=3)
    cards: list[Card] = Field(default=[], max_length=5)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/customers")
def list_customers() -> list[dict]:
    customers = db.list_customers(settings.database_path)
    result = []
    for customer in customers:
        customer["avatar"] = avatar_url(customer["id"])
        result.append(customer)
    return result


@app.get("/api/store")
def store() -> dict:
    return {"name": db.STORE_NAME, "username": "himal.luggage"}


@app.get("/api/customers/{customer_id}/messages")
def list_messages(customer_id: str) -> list[dict]:
    require_customer(customer_id)
    return db.list_messages(settings.database_path, customer_id)


@app.post("/api/customers/{customer_id}/messages", status_code=201)
def customer_sends(customer_id: str, body: NewCustomerMessage) -> dict:
    customer = require_customer(customer_id)
    return db.add_customer_message(settings.database_path, customer, body.text, body.payload)


@app.post("/api/customers/{customer_id}/seen")
def customer_reads(customer_id: str) -> dict:
    """The customer opened the chat. The store gets a read receipt."""
    require_customer(customer_id)
    return {"new_messages": db.mark_seen(settings.database_path, customer_id)}


@app.post("/api/store/messages", status_code=201)
def store_replies(
    body: NewStoreMessage,
    x_rahulcoolgram_key: Annotated[str, Header()] = "",
    idempotency_key: Annotated[str | None, Header(max_length=200)] = None,
) -> dict:
    """Our omnichannel API calls this to reply to a customer as the store."""
    expected = settings.rahulcoolgram_api_key.encode()
    if not hmac.compare_digest(x_rahulcoolgram_key.encode(), expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-RahulCoolGram-Key")
    require_customer(body.customer_id)
    if faults.use("outage_sends"):
        raise HTTPException(status_code=503, detail="Simulated outage")
    if faults.use("busy_sends"):
        raise HTTPException(
            status_code=429, detail="Simulated rate limit", headers={"Retry-After": "2"}
        )
    buttons = []
    for button in body.buttons:
        buttons.append(button.model_dump())
    cards = []
    for card in body.cards:
        cards.append(card.model_dump())
    message = db.add_store_message(
        settings.database_path, body.customer_id, body.text, idempotency_key, buttons, cards
    )
    if faults.use("lost_answers"):
        raise HTTPException(status_code=504, detail="Simulated: saved, but the answer was lost")
    return {"message_id": message["id"]}


@app.get("/api/faults")
def show_faults() -> Faults:
    return faults


@app.put("/api/faults")
def change_faults(body: Faults) -> Faults:
    set_faults(body)
    return faults


def require_customer(customer_id: str) -> dict:
    customer = db.get_customer(settings.database_path, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Unknown customer")
    return customer


def avatar_url(customer_id: str) -> str:
    return f"/static/avatars/{customer_id}.svg"
