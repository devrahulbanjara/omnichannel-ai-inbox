"""Keeps stores apart inside the database.

After use_org(), every transaction of the session runs as the role `inbox_app`, and Postgres
row-level security shows it only the rows of that store. Our own org filters stay; this is the
second lock. Sessions without a store (login, webhooks finding their channel, cleanup jobs) run as
the table owner and see everything.
"""

import uuid

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session


async def use_org(session: AsyncSession, org_id: uuid.UUID) -> None:
    """Limit the session to one store, from its next transaction on. Commits the current one."""
    await session.commit()
    session.info["org_id"] = str(org_id)


@event.listens_for(Session, "after_begin")
def limit_to_org(session: Session, _transaction, connection) -> None:
    org_id = session.info.get("org_id")
    if org_id is None:
        return
    # LOCAL: Postgres forgets both at commit or rollback, so a pooled connection is clean again.
    connection.execute(text("SET LOCAL ROLE inbox_app"))
    connection.execute(text("SELECT set_config('app.org_id', :org_id, true)"), {"org_id": org_id})
