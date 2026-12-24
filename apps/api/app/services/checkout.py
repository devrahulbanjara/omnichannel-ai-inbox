import re
import uuid

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.loop import AgentReply
from app.jobs.queue import add_job
from app.models import Conversation, Message, Order, Organization
from app.models.enums import Direction, OrderStatus, PaymentMethod
from app.services.message import MessageService
from app.services.order import OrderProblem, OrderService
from app.services.order_texts import already_placed_text, placed_text

POLITE = r"(?:\s|[!.,]|👍|🙏)*"
YES = re.compile(
    POLITE + r"(?:yes|yes please|yeah|ok|okay|confirm|hajur|ho|huncha|hunchha|hunxa|hus|"
    r"order garnus|हजुर|हो|हुन्छ|👍)" + POLITE,
    re.IGNORECASE,
)
NO = re.compile(POLITE + r"(?:no|cancel|nai|hoina|pardaina|होइन|पर्दैन)" + POLITE, re.IGNORECASE)
BUTTON = re.compile(r"(confirm|cancel):([0-9a-f-]{36})")


class CheckoutService:
    """What a "yes" or "no" to an offer does. No model takes part in it."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def handle(
        self, org: Organization, conversation: Conversation, history: list[Message]
    ) -> tuple[AgentReply, Message] | None:
        """Act on an answer to an offer and tell the customer, both in one transaction.
        None if the last message is not such an answer."""
        question = history[-1]
        choice, order_id = self._read_answer(question, history)
        if order_id is None:
            return None
        order = await self.session.get(Order, order_id)
        if order is None or order.conversation_id != conversation.id:
            return None

        message_service = MessageService(self.session)
        if not await message_service.is_waiting(conversation, question):
            await self.session.commit()
            return None
        if choice == "cancel":
            text = await self._cancel(order_id)
        else:
            text = await self._place(org, order_id)
        if text is None:
            await self.session.commit()
            return None
        message = await message_service.add_ai_message(conversation, text)
        await self.session.commit()
        return AgentReply(text, from_shortcut=True), message

    @staticmethod
    def _read_answer(question: Message, history: list[Message]) -> tuple[str, uuid.UUID | None]:
        """A button names its offer. A written "yes" counts only for an offer that is the store's
        newest message, so the customer has just read it."""
        button = BUTTON.fullmatch(question.payload or "")
        if button is not None:
            return button.group(1), uuid.UUID(button.group(2))

        store_message = None
        for message in history:
            if message.direction == Direction.OUT:
                store_message = message
        if store_message is None or store_message.order_id is None:
            return "", None
        if YES.fullmatch(question.text):
            return "confirm", store_message.order_id
        if NO.fullmatch(question.text):
            return "cancel", store_message.order_id
        return "", None

    async def _place(self, org: Organization, order_id: uuid.UUID) -> str:
        order_service = OrderService(self.session)
        order = await order_service.lock(order_id)
        if order.number is not None and order.status != OrderStatus.CANCELLED:
            return already_placed_text(order, org)
        try:
            order = await order_service.place(order_id)
        except OrderProblem as exc:
            logger.info("Order {} not placed: {}", order_id, exc)
            return f"{exc} Do you want me to make a new offer?"
        if order.payment_method == PaymentMethod.WALLET:
            await add_job(
                self.session,
                "send_payment_link",
                lock=f"payment-link:{order_id}",
                order_id=str(order_id),
            )
        return placed_text(order, org)

    async def _cancel(self, order_id: uuid.UUID) -> str | None:
        order_service = OrderService(self.session)
        order = await order_service.lock(order_id)
        if order.status != OrderStatus.QUOTED:
            return None  # a placed order is cancelled by staff
        await order_service.cancel(order)
        return "Hunchha, I did not order it. Aru kehi chahiyo?"
