"""Enumerations. StrEnum values store and serialize as plain strings."""

from enum import StrEnum


class ConversationStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


class ConversationOwner(StrEnum):
    """Who answers the customer. Only the owner can send messages."""

    AI = "ai"  # the AI agent replies
    STAFF = "staff"  # any store employee replies; the agent stays quiet


class Direction(StrEnum):
    IN = "in"  # from the customer
    OUT = "out"  # to the customer


class SenderType(StrEnum):
    CUSTOMER = "customer"  # the customer
    STAFF = "staff"  # a store employee
    AI = "ai"  # the AI agent


class ChannelType(StrEnum):
    RAHULCOOLGRAM = "rahulcoolgram"  # like Instagram
    RAHULCHAT = "rahulchat"  # like WhatsApp: phone numbers and a 24-hour reply window


class DeliveryStatus(StrEnum):
    """Outgoing messages only. Incoming messages have no delivery status."""

    QUEUED = "queued"  # saved, not yet handed to the channel
    SENT = "sent"  # the channel accepted it
    READ = "read"  # the customer opened it
    FAILED = "failed"  # the channel could not be reached or refused it
    UNKNOWN = "unknown"  # the channel never answered; it may have arrived


class HandoffReason(StrEnum):
    """Why the agent gave the conversation to staff."""

    CUSTOMER_ASKED = "customer_asked"  # wants to talk to a person
    COMPLAINT = "complaint"
    REFUND = "refund"
    CANNOT_ANSWER = "cannot_answer"  # the store's data has no answer
    REPLY_BLOCKED = "reply_blocked"  # guardrails refused both drafts
    TOO_MANY_MESSAGES = "too_many_messages"
    AI_UNAVAILABLE = "ai_unavailable"  # no model could answer
    PAYMENT_PROBLEM = "payment_problem"  # wrong amount, paid too late or a reused code


class CustomerFactKind(StrEnum):
    CITY = "city"
    CLOTHING_SIZE = "clothing_size"
    SHOE_SIZE = "shoe_size"
    FAVOURITE_COLOR = "favourite_color"
    INTEREST = "interest"  # what they shop for


class RunOutcome(StrEnum):
    ANSWERED = "answered"  # a model wrote the reply
    SHORTCUT = "shortcut"  # code wrote the reply
    HANDED_OFF = "handed_off"
    DROPPED = "dropped"  # not sent: staff took over or the customer wrote again


class RunStepKind(StrEnum):
    MODEL = "model"
    TOOL = "tool"
    GUARDRAIL = "guardrail"


class OrderStatus(StrEnum):
    QUOTED = "quoted"  # an offer the customer has not accepted
    PLACED = "placed"
    PACKED = "packed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class PaymentMethod(StrEnum):
    COD = "cod"  # cash on delivery
    WALLET = "wallet"  # checkout link
    QR = "qr"  # transfer; staff check the transaction code


class PaymentStatus(StrEnum):
    PENDING = "pending"
    REVIEW = "review"  # the customer sent a code; staff must check it
    PAID = "paid"
    EXPIRED = "expired"
    NEEDS_REFUND = "needs_refund"  # money arrived for a cancelled order


class UserRole(StrEnum):
    OWNER = "owner"  # everything, also settings and the audit log
    AGENT = "agent"  # conversations and orders
