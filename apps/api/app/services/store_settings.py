import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models import Organization, QuickReply, StoreInfo


class StoreSettingsService:
    """What a store sets up itself: the AI switch, store information and quick replies."""

    def __init__(self, session: AsyncSession, org: Organization) -> None:
        self.session = session
        self.org = org

    async def set_ai_enabled(self, enabled: bool) -> Organization:
        self.org.ai_enabled = enabled
        await self.session.commit()
        return self.org

    async def list_info(self) -> list[StoreInfo]:
        result = await self.session.scalars(
            select(StoreInfo).where(StoreInfo.org_id == self.org.id).order_by(StoreInfo.topic)
        )
        return list(result)

    async def save_info(self, topic: str, text: str) -> StoreInfo:
        """Create the topic, or replace its text."""
        item = await self.session.scalar(
            select(StoreInfo).where(StoreInfo.org_id == self.org.id, StoreInfo.topic == topic)
        )
        if item is None:
            item = StoreInfo(org_id=self.org.id, topic=topic)
            self.session.add(item)
        item.text = text
        await self.session.commit()
        return item

    async def delete_info(self, info_id: uuid.UUID) -> None:
        await self._delete(StoreInfo, info_id)

    async def list_quick_replies(self) -> list[QuickReply]:
        result = await self.session.scalars(
            select(QuickReply).where(QuickReply.org_id == self.org.id).order_by(QuickReply.title)
        )
        return list(result)

    async def add_quick_reply(self, title: str, text: str) -> QuickReply:
        existing = await self.session.scalar(
            select(QuickReply).where(QuickReply.org_id == self.org.id, QuickReply.title == title)
        )
        if existing is not None:
            raise ConflictError("A quick reply with this title exists")
        quick_reply = QuickReply(org_id=self.org.id, title=title, text=text)
        self.session.add(quick_reply)
        await self.session.commit()
        return quick_reply

    async def delete_quick_reply(self, quick_reply_id: uuid.UUID) -> None:
        await self._delete(QuickReply, quick_reply_id)

    async def _delete(self, model: type[StoreInfo] | type[QuickReply], row_id: uuid.UUID) -> None:
        row = await self.session.scalar(
            select(model).where(model.id == row_id, model.org_id == self.org.id)
        )
        if row is None:
            raise NotFoundError("Not found")
        await self.session.delete(row)
        await self.session.commit()
