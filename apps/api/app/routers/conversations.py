import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.agent.factory import get_agent
from app.agent.loop import Agent
from app.models import Conversation, Customer, CustomerFact, Message, Note
from app.routers.dependencies import CurrentConversation, CurrentOrg, CurrentUser, Session
from app.schemas.conversation import (
    AssigneeChange,
    ConversationRead,
    CustomerFactRead,
    LabelsChange,
    MergeCustomers,
    NoteRead,
    NoteWrite,
    OwnerChange,
    SameCustomerRead,
    StatusChange,
    Suggestion,
)
from app.schemas.error import ERROR_RESPONSES
from app.schemas.message import MessageCreate, MessageRead
from app.services.agent_reply import AgentReplyService
from app.services.audit import add_audit_entry
from app.services.conversation import ConversationService
from app.services.customer import CustomerService
from app.services.customer_memory import CustomerMemoryService
from app.services.message import MessageService

router = APIRouter(prefix="/conversations", tags=["inbox"], responses=ERROR_RESPONSES)


@router.get("", response_model=list[ConversationRead])
async def list_conversations(session: Session, org: CurrentOrg) -> list[Conversation]:
    return await ConversationService(session).list_recent(org)


@router.post("/{conversation_id}/read", response_model=ConversationRead)
async def mark_conversation_read(
    session: Session, conversation: CurrentConversation
) -> Conversation:
    return await ConversationService(session).mark_read(conversation)


@router.put("/{conversation_id}/owner", response_model=ConversationRead)
async def set_conversation_owner(
    body: OwnerChange, session: Session, conversation: CurrentConversation, user: CurrentUser
) -> Conversation:
    """Give the conversation to the AI, or take it over. Only the owner can send messages."""
    add_audit_entry(session, user, "conversation.owner", conversation.customer_name, body.owner)
    return await ConversationService(session).set_owner(conversation, body.owner, user)


@router.put("/{conversation_id}/assignee", response_model=ConversationRead)
async def assign_conversation(
    body: AssigneeChange, session: Session, conversation: CurrentConversation
) -> Conversation:
    """Give a staff conversation to one person, or to nobody."""
    return await ConversationService(session).assign(conversation, body.user_id)


@router.put("/{conversation_id}/status", response_model=ConversationRead)
async def set_conversation_status(
    body: StatusChange, session: Session, conversation: CurrentConversation
) -> Conversation:
    """Resolve or reopen. A resolved conversation opens again when the customer writes."""
    return await ConversationService(session).set_status(conversation, body.status)


@router.put("/{conversation_id}/labels", response_model=ConversationRead)
async def set_conversation_labels(
    body: LabelsChange, session: Session, conversation: CurrentConversation
) -> Conversation:
    return await ConversationService(session).set_labels(conversation, body.labels)


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
async def list_messages(session: Session, conversation: CurrentConversation) -> list[Message]:
    return await MessageService(session).list_for(conversation)


@router.post("/{conversation_id}/messages", status_code=201, response_model=MessageRead)
async def send_staff_reply(
    body: MessageCreate,
    session: Session,
    conversation: CurrentConversation,
    user: CurrentUser,
    idempotency_key: Annotated[
        str | None,
        Header(
            max_length=100,
            description="Any unique string per reply. Resending with the same key "
            "returns the first message instead of creating a second one",
        ),
    ] = None,
) -> Message:
    message_service = MessageService(session)
    return await message_service.send_staff_reply(conversation, user, body.text, idempotency_key)


@router.post("/{conversation_id}/template", status_code=201, response_model=MessageRead)
async def send_template(
    session: Session, conversation: CurrentConversation, user: CurrentUser
) -> Message:
    """The approved follow-up text, for channels whose 24-hour reply window is closed."""
    return await MessageService(session).send_template(conversation, user)


@router.get("/{conversation_id}/same-customer", response_model=list[SameCustomerRead])
async def find_same_customer(session: Session, conversation: CurrentConversation) -> list[Customer]:
    """Other customer records with the same phone number, e.g. from another channel."""
    return await CustomerService(session).find_same(conversation.customer)


@router.post("/{conversation_id}/same-customer", response_model=ConversationRead)
async def merge_customers(
    body: MergeCustomers,
    session: Session,
    conversation: CurrentConversation,
    user: CurrentUser,
) -> Conversation:
    """Staff confirm that both records are one person. This cannot be undone."""
    add_audit_entry(session, user, "customer.merge", conversation.customer_name)
    await CustomerService(session).merge(conversation.customer, body.other_customer_id)
    return conversation


@router.post("/{conversation_id}/suggestion", response_model=Suggestion)
async def suggest_reply(
    session: Session,
    conversation: CurrentConversation,
    agent: Annotated[Agent, Depends(get_agent)],
) -> Suggestion:
    """A draft from the AI for staff to edit. Nothing is sent."""
    text = await AgentReplyService(session, agent).suggest(conversation)
    return Suggestion(text=text)


@router.get("/{conversation_id}/notes", response_model=list[NoteRead])
async def list_notes(session: Session, conversation: CurrentConversation) -> list[Note]:
    return await ConversationService(session).list_notes(conversation)


@router.post("/{conversation_id}/notes", status_code=201, response_model=NoteRead)
async def add_note(
    body: NoteWrite, session: Session, conversation: CurrentConversation, user: CurrentUser
) -> Note:
    """An internal note. Customers and the AI never see it."""
    return await ConversationService(session).add_note(conversation, user, body.text)


@router.get("/{conversation_id}/customer-facts", response_model=list[CustomerFactRead])
async def list_customer_facts(
    session: Session, conversation: CurrentConversation
) -> list[CustomerFact]:
    """What the AI remembers about this customer."""
    return await CustomerMemoryService(session).list_for(conversation.customer_id)


@router.delete("/{conversation_id}/customer-facts/{fact_id}", status_code=204)
async def forget_customer_fact(
    fact_id: uuid.UUID, session: Session, conversation: CurrentConversation
) -> None:
    await CustomerMemoryService(session).forget(conversation.org_id, fact_id)
