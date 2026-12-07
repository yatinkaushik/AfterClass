"""Validate authored Moment content and canonicalize outbound music links."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.schemas.music import MusicMetadata
from app.services.double_dates import clean_text
from app.services.moments import ACTIVITIES, CATEGORIES, SELECTED_LIMIT
from app.services.music_content import track_content

Kind = Literal["text", "photo", "poll", "music", "activity"]
Audience = Literal["matches", "campus", "selected"]
Reaction = Literal["heart", "laugh", "fire", "surprise", "thumbs_up", "relatable"]
AccountId = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
PhotoId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
PollOption = Annotated[str, Field(max_length=80)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AudienceDraft(Body):
    audience: Audience = "matches"
    recipient_ids: list[AccountId] = Field(default_factory=list, max_length=SELECTED_LIMIT)
    confirm_broader: bool = Field(default=False, strict=True)


class Publication(AudienceDraft):
    client_id: UUID
    kind: Kind
    category: str = Field(max_length=24)
    text: str = Field(default="", max_length=1000)
    photo_id: PhotoId | None = None
    options: list[PollOption] = Field(default_factory=list, max_length=4)
    music: MusicMetadata | None = None
    activity: str | None = Field(default=None, max_length=40)


def publication_content(payload: Publication) -> tuple[str, list[str], dict]:
    text = clean_text(payload.text, public_plan=True)
    if payload.category not in CATEGORIES or len(text) > settings.MOMENT_TEXT_LIMIT:
        raise HTTPException(422, "Choose a category and keep your Moment within the text limit.")
    for kind, field in (("photo", payload.photo_id), ("music", payload.music), ("activity", payload.activity)):
        if (payload.kind == kind) != (field is not None):
            raise HTTPException(422, "Complete the fields for the chosen Moment type.")
    if payload.kind in {"text", "poll"} and not text:
        raise HTTPException(422, "Write a question or something to share.")
    options = [clean_text(label, public_plan=True) for label in payload.options]
    if payload.kind == "poll":
        if len(options) < 2 or not all(options) or len({item.casefold() for item in options}) != len(options):
            raise HTTPException(422, "Give the poll two to four different answers.")
    elif options:
        raise HTTPException(422, "Only polls have answer options.")
    content = {}
    if payload.music:
        content = track_content(payload.music)
    if payload.kind == "activity":
        if payload.activity not in ACTIVITIES:
            raise HTTPException(422, "Choose a campus activity.")
        content["activity"] = payload.activity
    return text, options, content
