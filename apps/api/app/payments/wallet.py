"""CoolPay, the simulated wallet. We ask it what was paid; a callback alone proves nothing."""

from dataclasses import dataclass

import httpx

from app.core.config import settings

TIMEOUT_SECONDS = 5


class WalletError(Exception):
    pass


@dataclass
class WalletPayment:
    id: str
    status: str  # pending, completed or cancelled
    amount: int
    reference: str
    checkout_url: str


class WalletClient:
    async def create(self, reference: str, amount: int, description: str) -> WalletPayment:
        """Start a payment. The same reference returns the first payment."""
        body = {"reference": reference, "amount": amount, "description": description}
        return await self._request("POST", "/wallet/api/payments", json=body)

    async def look_up(self, payment_id: str) -> WalletPayment:
        return await self._request("GET", f"/wallet/api/payments/{payment_id}")

    async def _request(self, method: str, path: str, json: dict | None = None) -> WalletPayment:
        try:
            async with httpx.AsyncClient(
                base_url=settings.wallet_url, timeout=TIMEOUT_SECONDS
            ) as client:
                response = await client.request(
                    method, path, json=json, headers={"X-Wallet-Key": settings.wallet_api_key}
                )
            response.raise_for_status()
            data = response.json()
            return WalletPayment(
                data["id"], data["status"], data["amount"], data["reference"], data["checkout_url"]
            )
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise WalletError(f"CoolPay request failed: {exc}") from exc
