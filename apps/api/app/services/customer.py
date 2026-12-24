import uuid

from sqlalchemy import Select, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models import Conversation, Customer, CustomerFact, CustomerIdentity, Order


class CustomerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find_same(self, customer: Customer) -> list[Customer]:
        """Records with the same phone number on other channels. Two accounts on one channel stay
        apart: a joined record could not tell which of them a reply is for."""
        if customer.phone is None:
            return []
        result = await self.session.scalars(
            select(Customer).where(
                Customer.org_id == customer.org_id,
                Customer.phone == customer.phone,
                Customer.id != customer.id,
                Customer.id.not_in(self._on_same_channel(customer)),
            )
        )
        return list(result)

    @staticmethod
    def _on_same_channel(customer: Customer) -> Select:
        own_channels = select(CustomerIdentity.channel_id).where(
            CustomerIdentity.customer_id == customer.id
        )
        return select(CustomerIdentity.customer_id).where(
            CustomerIdentity.channel_id.in_(own_channels)
        )

    async def merge(self, customer: Customer, other_id: uuid.UUID) -> None:
        """Move everything of the other record to this one. Remembered facts of this one win."""
        other = None
        for candidate in await self.find_same(customer):
            if candidate.id == other_id:
                other = candidate
        if other is None:
            raise ConflictError(
                "Only records with the same phone number on different channels can be joined"
            )

        own_kinds = select(CustomerFact.kind).where(CustomerFact.customer_id == customer.id)
        await self.session.execute(
            delete(CustomerFact).where(
                CustomerFact.customer_id == other.id, CustomerFact.kind.in_(own_kinds)
            )
        )
        for model in (CustomerFact, CustomerIdentity, Conversation, Order):
            await self.session.execute(
                update(model).where(model.customer_id == other.id).values(customer_id=customer.id)
            )
        await self.session.delete(other)
        await self.session.commit()
