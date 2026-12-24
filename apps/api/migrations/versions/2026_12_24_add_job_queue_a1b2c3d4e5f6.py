"""add the job queue tables and new delivery statuses

Revision ID: a1b2c3d4e5f6
Revises: 57e211cbff48
Create Date: 2026-12-24

"""

from collections.abc import Sequence

from alembic import op
from procrastinate.schema import SchemaManager

revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "57e211cbff48"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUS_CHECK = "ck_messages_delivery_status_valid"


def upgrade() -> None:
    # The library's own schema. A later procrastinate version may need its published migrations.
    cursor = op.get_bind().connection.cursor()  # the raw cursor accepts several statements
    cursor.execute(SchemaManager.get_schema())
    cursor.close()

    op.create_index(op.f("ix_messages_external_id"), "messages", ["external_id"])
    op.drop_constraint(op.f(STATUS_CHECK), "messages", type_="check")
    op.create_check_constraint(
        op.f(STATUS_CHECK),
        "messages",
        "delivery_status IN ('queued', 'sent', 'read', 'failed', 'unknown')",
    )


def downgrade() -> None:
    op.execute("UPDATE messages SET delivery_status = 'sent' WHERE delivery_status = 'read'")
    op.execute("UPDATE messages SET delivery_status = 'failed' WHERE delivery_status = 'unknown'")
    op.drop_constraint(op.f(STATUS_CHECK), "messages", type_="check")
    op.create_check_constraint(
        op.f(STATUS_CHECK), "messages", "delivery_status IN ('queued', 'sent', 'failed')"
    )
    op.drop_index(op.f("ix_messages_external_id"), table_name="messages")

    op.execute(
        """
        DO $$
        DECLARE item record;
        BEGIN
            FOR item IN SELECT tablename FROM pg_tables
                WHERE schemaname = current_schema() AND tablename LIKE 'procrastinate\\_%'
            LOOP EXECUTE format('DROP TABLE %I CASCADE', item.tablename); END LOOP;
            FOR item IN SELECT p.oid::regprocedure AS signature FROM pg_proc p
                WHERE p.pronamespace = current_schema()::regnamespace
                AND p.proname LIKE 'procrastinate\\_%'
            LOOP EXECUTE format('DROP FUNCTION %s CASCADE', item.signature); END LOOP;
            FOR item IN SELECT t.typname FROM pg_type t
                WHERE t.typnamespace = current_schema()::regnamespace
                AND t.typname LIKE 'procrastinate\\_%' AND t.typtype IN ('e', 'c')
            LOOP EXECUTE format('DROP TYPE %I CASCADE', item.typname); END LOOP;
        END $$;
        """
    )
