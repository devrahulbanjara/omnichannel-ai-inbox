from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import timedelta


@dataclass
class CustomerWrote:
    """A customer's message, in the same shape for every channel."""

    event_id: str
    message_id: str
    user_id: str  # the customer's id on the channel
    name: str
    text: str
    username: str | None = None
    phone: str | None = None  # only if the channel knows it for sure
    payload: str | None = None  # of the button they tapped


@dataclass
class CustomerRead:
    """A customer opened the store's messages."""

    event_id: str
    message_ids: list[str]


class DeliveryError(Exception):
    """The channel did not accept the message. The text is shown to staff."""

    def __init__(
        self,
        message: str,
        temporary: bool = False,
        retry_after: float | None = None,
        maybe_delivered: bool = False,
    ) -> None:
        super().__init__(message)
        self.temporary = temporary  # worth another try
        self.retry_after = retry_after  # seconds, when the channel says so
        self.maybe_delivered = maybe_delivered  # no answer came, so nobody knows


class ChannelAdapter(ABC):
    """Sends messages out through one messaging app. A new app is one new subclass, its webhook
    route, and one line in registry.py."""

    # How long after the customer's last message free text is allowed. None: always.
    reply_window: timedelta | None = None

    @abstractmethod
    async def send(
        self,
        external_user_id: str,
        text: str,
        idempotency_key: str,
        buttons: list[dict[str, str]],
        cards: list[dict[str, str]],
        template: str | None,
    ) -> str:
        """Send text to the customer; return the channel's id for the message. The channel
        ignores a key it has already seen, so a repeat after a crash is harmless.
        Raises DeliveryError."""
