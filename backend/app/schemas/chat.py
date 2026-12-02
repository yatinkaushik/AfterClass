from typing import Literal

from pydantic import BaseModel, Field

Reaction = Literal["heart", "laugh", "fire", "surprise", "sad", "thumbs_up"]
OpeningCategory = Literal["funny", "personality", "music", "college", "dating", "hypothetical", "deep", "food", "travel"]


class OpeningMoveDraft(BaseModel):
    category: OpeningCategory
    question: str = Field(min_length=5, max_length=180)


class ChatPreferencesDraft(BaseModel):
    opening_moves: list[OpeningMoveDraft] = Field(default_factory=list, max_length=3)
    match_note: str | None = Field(default=None, max_length=280)


class ConversationUpdate(BaseModel):
    muted: bool | None = None
    archived: bool | None = None
    marked_unread: bool | None = None
    reminder_hours: Literal[24, 48, 72, 168] | None = None


class MessageEdit(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class ReactionUpdate(BaseModel):
    emoji: Reaction | None
