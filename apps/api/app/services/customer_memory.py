import re
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.privacy import hide_personal_data
from app.models import CustomerFact
from app.models.base import utc_now
from app.models.enums import CustomerFactKind

LONG_NUMBER = re.compile(r"\d{5,}")


class CustomerMemoryService:
    """Lasting facts about a customer, one value per kind. The newest value wins."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for(self, customer_id: uuid.UUID) -> list[CustomerFact]:
        result = await self.session.scalars(
            select(CustomerFact)
            .where(CustomerFact.customer_id == customer_id)
            .order_by(CustomerFact.kind)
        )
        return list(result)

    async def remember(
        self,
        org_id: uuid.UUID,
        customer_id: uuid.UUID,
        kind: CustomerFactKind,
        value: str,
        source_message_id: uuid.UUID | None,
    ) -> bool:
        """Save the fact. Returns False for contact data, which does not belong here."""
        value = " ".join(value.split())  # one line, so it cannot look like a new prompt section
        if hide_personal_data(value) != value or LONG_NUMBER.search(value):
            return False
        new_values = {
            "value": value,
            "source_message_id": source_message_id,
            "updated_at": utc_now(),
        }
        await self.session.execute(
            insert(CustomerFact)
            .values(
                id=uuid.uuid7(), org_id=org_id, customer_id=customer_id, kind=kind, **new_values
            )
            .on_conflict_do_update(index_elements=["customer_id", "kind"], set_=new_values)
        )
        return True

    async def forget(self, org_id: uuid.UUID, fact_id: uuid.UUID) -> None:
        fact = await self.session.scalar(
            select(CustomerFact).where(CustomerFact.id == fact_id, CustomerFact.org_id == org_id)
        )
        if fact is None:
            raise NotFoundError("Fact not found")
        await self.session.delete(fact)
        await self.session.commit()
