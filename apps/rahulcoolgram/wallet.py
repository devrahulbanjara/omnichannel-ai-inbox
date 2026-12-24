"""FoneDey: a simulated wallet. No real money.

The store creates a payment, the customer pays on the checkout page, the store gets a signed
webhook and then asks this API what really happened.
"""

import hmac
import html
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

import db
from settings import settings

router = APIRouter(prefix="/wallet")

PAGE = """<!doctype html><meta name="viewport" content="width=device-width"><title>FoneDey</title>
<style>body{{font:16px system-ui;background:#f3f0fa;display:grid;place-items:center;height:100vh;
margin:0}}main{{background:#fff;padding:32px;border-radius:16px;width:300px;text-align:center}}
h1{{color:#5b2fc4;font-size:20px}}b{{font-size:28px}}button{{width:100%;padding:12px;margin-top:10px;
border:0;border-radius:10px;font:inherit;cursor:pointer}}.pay{{background:#5b2fc4;color:#fff}}
small{{color:#666}}</style>
<main><h1>FoneDey</h1><p>Himal Luggage Co.<br>{description}</p><b>Rs {amount:,}</b>{action}
<p><small>Simulation. No real money moves.</small></p></main>"""
BUTTONS = """<form method="post"><button class="pay" name="pay">Pay</button></form>
<form method="post" action="{id}/cancel"><button>Cancel</button></form>"""


class NewPayment(BaseModel):
    reference: str = Field(min_length=1, max_length=100)
    amount: int = Field(gt=0)
    description: str = Field(max_length=200)


def check_key(x_wallet_key: Annotated[str, Header()] = "") -> None:
    if not hmac.compare_digest(x_wallet_key.encode(), settings.wallet_api_key.encode()):
        raise HTTPException(status_code=401, detail="Wrong X-Wallet-Key")


@router.post("/api/payments", dependencies=[Depends(check_key)])
def create_payment(body: NewPayment) -> dict:
    payment = db.add_payment(settings.database_path, body.reference, body.amount, body.description)
    return for_store(payment)


@router.get("/api/payments/{payment_id}", dependencies=[Depends(check_key)])
def look_up_payment(payment_id: str) -> dict:
    return for_store(require_payment(payment_id))


@router.get("/pay/{payment_id}", response_class=HTMLResponse)
def checkout_page(payment_id: str) -> str:
    payment = require_payment(payment_id)
    action = f"<p>Payment {payment['status']}. You can close this page.</p>"
    if payment["status"] == "pending":
        action = BUTTONS.format(id=payment["id"])
    return PAGE.format(
        description=html.escape(payment["description"]), amount=payment["amount"], action=action
    )


@router.post("/pay/{payment_id}")
def pay(payment_id: str) -> RedirectResponse:
    require_payment(payment_id)
    db.finish_payment(settings.database_path, payment_id, "completed")
    return RedirectResponse(f"/wallet/pay/{payment_id}", status_code=303)


@router.post("/pay/{payment_id}/cancel")
def cancel(payment_id: str) -> RedirectResponse:
    require_payment(payment_id)
    db.finish_payment(settings.database_path, payment_id, "cancelled")
    return RedirectResponse(f"/wallet/pay/{payment_id}", status_code=303)


def require_payment(payment_id: str) -> dict:
    payment = db.get_payment(settings.database_path, payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Unknown payment")
    return payment


def for_store(payment: dict) -> dict:
    return {
        "id": payment["id"],
        "reference": payment["reference"],
        "amount": payment["amount"],
        "status": payment["status"],
        "checkout_url": f"{settings.public_url}/wallet/pay/{payment['id']}",
    }
