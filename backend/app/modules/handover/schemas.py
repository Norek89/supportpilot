import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, StringConstraints

from app.modules.chat.models import ConversationStatus
from app.modules.handover.models import TicketStatus

NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
ReplyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class TicketBrief(BaseModel):
    id: uuid.UUID
    number: int
    status: TicketStatus
    subject: str


class ConversationListItem(BaseModel):
    id: uuid.UUID
    status: ConversationStatus
    handover_reason: str | None
    assigned_user_id: uuid.UUID | None
    assignee_name: str | None
    started_at: datetime
    last_message_at: datetime
    preview: str | None
    preview_sender: str | None
    ticket: TicketBrief | None


class ConversationList(BaseModel):
    items: list[ConversationListItem]


class NoteOut(BaseModel):
    id: uuid.UUID
    content: str
    author_name: str | None
    created_at: datetime


class TicketOut(BaseModel):
    id: uuid.UUID
    number: int
    status: TicketStatus
    subject: str
    reason: str
    assignee_id: uuid.UUID | None
    assignee_name: str | None
    conversation_id: uuid.UUID
    conversation_status: ConversationStatus | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    notes: list[NoteOut] = []


class TicketList(BaseModel):
    items: list[TicketOut]


class ConversationDetail(BaseModel):
    conversation: ConversationListItem
    # Messages as the widget sees them, plus internal source scores for bot answers.
    messages: list[dict[str, Any]]
    ticket: TicketOut | None


class Agent(BaseModel):
    id: uuid.UUID
    name: str


class AgentList(BaseModel):
    items: list[Agent]


class InboxSummary(BaseModel):
    waiting: int
    mine: int


class OperatorReply(BaseModel):
    content: ReplyText


class NoteIn(BaseModel):
    content: NoteText


class TicketUpdate(BaseModel):
    """Omitted fields stay unchanged; ``assignee_id: null`` unassigns."""

    status: TicketStatus | None = None
    assignee_id: uuid.UUID | None = None
    subject: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None
