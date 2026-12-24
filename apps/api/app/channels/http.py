import httpx

from app.channels.base import DeliveryError

TIMEOUT_SECONDS = 5


async def post_message(
    channel_name: str, url: str, body: dict, headers: dict[str, str]
) -> httpx.Response:
    """POST to a channel's API, with every failure turned into a DeliveryError."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(url, json=body, headers=headers)
    except httpx.ConnectError as exc:
        raise DeliveryError(f"Could not reach {channel_name}", temporary=True) from exc
    except httpx.HTTPError as exc:  # the request may have arrived before this failed
        raise DeliveryError(
            f"{channel_name} did not answer in time", temporary=True, maybe_delivered=True
        ) from exc

    if response.is_error:
        retry_after = response.headers.get("Retry-After", "")
        raise DeliveryError(
            f"{channel_name} refused the message ({response.status_code})",
            temporary=response.status_code == 429 or response.is_server_error,
            retry_after=float(retry_after) if retry_after.isdigit() else None,
            maybe_delivered=response.status_code == 504,  # a gateway gave up waiting
        )
    return response
