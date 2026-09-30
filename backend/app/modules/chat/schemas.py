import re
import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
ORIGIN = re.compile(r"^https?://[a-z0-9.-]+(:\d{1,5})?$")
MAX_ORIGINS = 20

WidgetText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


# --- public widget API -------------------------------------------------------------------


class WidgetConfigOut(BaseModel):
    title: str
    greeting: str
    color: str
    position: Literal["right", "left"]
    privacy_url: str | None
    locale: str


class StartConversation(BaseModel):
    key: Annotated[
        str, StringConstraints(min_length=10, max_length=64, pattern=r"^wk_[A-Za-z0-9_-]+$")
    ]
    locale: Literal["de", "en"] = "de"


class ConversationStarted(BaseModel):
    conversation_id: uuid.UUID
    token: str


class VisitorMessageIn(BaseModel):
    content: WidgetText


class MessagesOut(BaseModel):
    items: list[dict[str, Any]]


# --- admin API -------------------------------------------------------------------------


class WidgetSettings(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] = (
        "Kundenservice"
    )
    greeting: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
    ] = "Hallo! Wie können wir Ihnen helfen?"
    color: str = "#2553e6"
    position: Literal["right", "left"] = "right"
    privacy_url: Annotated[str, StringConstraints(max_length=500)] | None = None

    @field_validator("color")
    @classmethod
    def _color(cls, value: str) -> str:
        if not HEX_COLOR.fullmatch(value):
            raise ValueError("color must be #RRGGBB")
        return value.lower()

    @field_validator("privacy_url")
    @classmethod
    def _privacy_url(cls, value: str | None) -> str | None:
        if value and not value.startswith("https://"):
            raise ValueError("privacy_url must start with https://")
        return value or None


class WidgetChannelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_key: str
    is_enabled: bool
    allowed_origins: list[str]
    settings: WidgetSettings


class WidgetChannelUpdate(BaseModel):
    is_enabled: bool | None = None
    allowed_origins: list[str] | None = Field(default=None, max_length=MAX_ORIGINS)
    settings: WidgetSettings | None = None

    @field_validator("allowed_origins")
    @classmethod
    def _origins(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned: list[str] = []
        for raw in values:
            origin = raw.strip().lower().rstrip("/")
            if not ORIGIN.fullmatch(origin):
                raise ValueError(f"invalid origin: {raw[:80]}")
            if origin not in cleaned:
                cleaned.append(origin)
        return cleaned
