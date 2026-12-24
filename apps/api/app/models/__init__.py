"""Model registry. Importing this package registers all tables on Base.metadata."""

from app.models.ai_run import AiRun, AiRunStep
from app.models.audit_entry import AuditEntry
from app.models.base import Base
from app.models.channel import Channel
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.customer_fact import CustomerFact
from app.models.customer_identity import CustomerIdentity
from app.models.delivery_zone import DeliveryZone
from app.models.message import Message
from app.models.note import Note
from app.models.order import Order, OrderItem
from app.models.organization import Organization
from app.models.payment import Payment
from app.models.product import Product
from app.models.product_variant import ProductVariant
from app.models.quick_reply import QuickReply
from app.models.store_info import StoreInfo
from app.models.user import LoginSession, User
from app.models.webhook_event import WebhookEvent

__all__ = [
    "AiRun",
    "AiRunStep",
    "AuditEntry",
    "Base",
    "Channel",
    "Customer",
    "CustomerFact",
    "CustomerIdentity",
    "Conversation",
    "DeliveryZone",
    "LoginSession",
    "Message",
    "Note",
    "Order",
    "OrderItem",
    "Organization",
    "Payment",
    "Product",
    "ProductVariant",
    "QuickReply",
    "StoreInfo",
    "User",
    "WebhookEvent",
]
