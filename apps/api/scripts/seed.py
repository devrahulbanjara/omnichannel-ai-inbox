"""Seed demo data for local development: `uv run python -m scripts.seed [--reset]`.

Customers are RahulCoolGram's demo customers, linked by their RahulCoolGram ids, so new messages
from those customers land in these conversations. The seeded history exists only in the inbox.
Every demo store also gets its products (scripts/demo_catalog.py).
"""

import asyncio
import itertools
import random
import re
import sys
from datetime import timedelta

from loguru import logger
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.core.passwords import hash_password
from app.main import STATIC_DIR
from app.models import (
    Base,
    Channel,
    Conversation,
    Customer,
    CustomerIdentity,
    DeliveryZone,
    Message,
    Organization,
    Product,
    ProductVariant,
    QuickReply,
    StoreInfo,
    User,
)
from app.models.base import utc_now
from app.models.enums import ChannelType, DeliveryStatus, Direction, SenderType, UserRole
from scripts.demo_catalog import DELIVERY_ZONES, DEMO_STORES, QUICK_REPLIES, STORE_INFO, DemoStore

# (RahulCoolGram id, name, username, [(minutes ago, sender, text)])
DEMO_CHATS = [
    (
        "anisha",
        "Anisha Karki",
        "anisha.k",
        [(6, "customer", "What is the price of the travel backpack?")],
    ),
    (
        "sujan",
        "Sujan Maharjan",
        "sujan.mhj",
        [
            (45, "customer", "Do you have the 24-inch suitcase in black?"),
            (42, "staff", "Yes, the Everest Hardshell 24-inch comes in black. It is Rs 5,900."),
            (30, "customer", "Can you deliver to Baneshwor?"),
        ],
    ),
    (
        "bikash",
        "Bikash Thapa",
        "bikash_thapa",
        [
            (180, "customer", "Is the duffel bag waterproof?"),
            (175, "staff", "It is water resistant, good for rain, not for full soaking."),
            (170, "customer", "Ok thank you"),
        ],
    ),
]
SENDERS = {
    "customer": (Direction.IN, SenderType.CUSTOMER),
    "staff": (Direction.OUT, SenderType.STAFF),
}
DEMO_PASSWORD = "demo-password"
PASSWORD_HASH = hash_password(DEMO_PASSWORD)
DEMO_USERS = [
    ("Rahul", "owner@himal.test", UserRole.OWNER),
    ("Asmita", "asmita@himal.test", UserRole.AGENT),
]
SECOND_STORE_USERS = [("Other owner", "owner@other.test", UserRole.OWNER)]
STOCK_LEVELS = [0, 2, 5, 8, 12, 20, 35]  # 0 means out of stock


async def seed_demo_data(session: AsyncSession) -> None:
    """The first store with its chats, then the other stores. All stores get their products."""
    org = Organization(name=DEMO_STORES[0].name)
    session.add(org)
    await session.flush()  # assigns org.id
    channel = Channel(org_id=org.id, type=ChannelType.RAHULCOOLGRAM, name="RahulCoolGram")
    session.add(channel)
    await session.flush()

    for external_id, name, username, messages in DEMO_CHATS:
        customer = Customer(org_id=org.id, name=name)
        session.add(customer)
        await session.flush()
        session.add(
            CustomerIdentity(
                org_id=org.id,
                customer_id=customer.id,
                channel_id=channel.id,
                external_user_id=external_id,
                username=username,
            )
        )
        conversation = Conversation(
            org_id=org.id, customer=customer, channel=channel, last_message_at=utc_now()
        )
        session.add(conversation)
        await session.flush()

        for minutes_ago, sender, body in messages:
            direction, sender_type = SENDERS[sender]
            at = utc_now() - timedelta(minutes=minutes_ago)
            session.add(
                Message(
                    org_id=org.id,
                    conversation_id=conversation.id,
                    direction=direction,
                    sender_type=sender_type,
                    text=body,
                    delivery_status=DeliveryStatus.SENT if direction == Direction.OUT else None,
                    created_at=at,
                )
            )
            conversation.last_message_at = at
            if sender == "customer":
                conversation.last_customer_message_at = at
            conversation.last_message_text = body

    add_products(session, org, DEMO_STORES[0])
    add_users(session, org, DEMO_USERS)
    session.add(Channel(org_id=org.id, type=ChannelType.RAHULCHAT, name="RahulChat"))
    org.free_delivery_from = 10000
    org.wallet_id = "himal.luggage"
    for name, cities, fee, days in DELIVERY_ZONES:
        session.add(DeliveryZone(org_id=org.id, name=name, cities=cities, fee=fee, days=days))
    for topic, info in STORE_INFO:
        session.add(StoreInfo(org_id=org.id, topic=topic, text=info))
    for title, reply in QUICK_REPLIES:
        session.add(QuickReply(org_id=org.id, title=title, text=reply))
    for demo_store in DEMO_STORES[1:]:
        # Added after the first store, so the first store stays the oldest organization.
        other_org = Organization(name=demo_store.name)
        session.add(other_org)
        await session.flush()
        add_products(session, other_org, demo_store)
        if demo_store is DEMO_STORES[1]:
            add_users(session, other_org, SECOND_STORE_USERS)


def add_users(
    session: AsyncSession, org: Organization, users: list[tuple[str, str, UserRole]]
) -> None:
    for name, email, role in users:
        session.add(
            User(org_id=org.id, name=name, email=email, role=role, password_hash=PASSWORD_HASH)
        )


def find_image(product_name: str) -> str | None:
    path = f"products/{product_name.lower().replace(' ', '-')}.svg"
    return path if (STATIC_DIR / path).exists() else None


def add_products(session: AsyncSession, org: Organization, demo_store: DemoStore) -> None:
    """One variant per combination of option values, e.g. every color in every size."""
    for number, demo_product in enumerate(demo_store.products, start=1):
        product = Product(
            org_id=org.id,
            name=demo_product.name,
            description=demo_product.description,
            category=demo_product.category,
            image_path=find_image(demo_product.name),
        )
        option_names = list(demo_product.options.keys())
        value_lists = list(demo_product.options.values())

        for values in itertools.product(*value_lists):
            price = demo_product.price
            sku_parts = [demo_store.sku_prefix, f"{number:02d}"]
            for value in values:
                price += demo_product.extra_price.get(value, 0)
                sku_parts.append(re.sub(r"[^A-Z0-9]", "", value.upper()))  # "24 inch" -> "24INCH"
            sku = "-".join(sku_parts)  # e.g. HLC-01-BLACK-24INCH
            stock = random.Random(sku).choice(STOCK_LEVELS)  # same stock on every seed run

            variant = ProductVariant(
                org_id=org.id,
                sku=sku,
                options=dict(zip(option_names, values, strict=True)),
                price=price,
                stock=stock,
            )
            product.variants.append(variant)
        session.add(product)


async def main(reset: bool) -> None:
    async with SessionLocal() as session:
        if reset:
            table_names = []
            for table in Base.metadata.sorted_tables:
                table_names.append(table.name)
            await session.execute(text(f"TRUNCATE {', '.join(table_names)}"))
            logger.info("Deleted all data")
        elif await session.scalar(select(func.count()).select_from(Organization)):
            logger.info("Database already has data, nothing to seed. Use --reset to start over")
            return
        await seed_demo_data(session)
        await session.commit()
        logger.info(
            "Seeded {} demo conversations and {} stores with products",
            len(DEMO_CHATS),
            len(DEMO_STORES),
        )


if __name__ == "__main__":
    asyncio.run(main(reset="--reset" in sys.argv))
