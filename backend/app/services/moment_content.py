"""Validate authored Moment content and canonicalize outbound music links."""
import re
from typing import Annotated, Literal
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.services.double_dates import clean_text
from app.services.moments import ACTIVITIES, CATEGORIES, SELECTED_LIMIT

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


class Music(Body):
    track: str = Field(max_length=100)
    artist: str = Field(max_length=100)
    album: str = Field(default="", max_length=100)
    link: str = Field(default="", max_length=500)


class Publication(AudienceDraft):
    client_id: UUID
    kind: Kind
    category: str = Field(max_length=24)
    text: str = Field(default="", max_length=1000)
    photo_id: PhotoId | None = None
    options: list[PollOption] = Field(default_factory=list, max_length=4)
    music: Music | None = None
    activity: str | None = Field(default=None, max_length=40)


def music_link(value: str) -> str:
    if not value.strip():
        return ""
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme == "https" and not parsed.fragment and "\\" not in value:
            if parsed.netloc == "open.spotify.com" and re.fullmatch(r"/(?:track|album)/[A-Za-z0-9]{22}", parsed.path):
                return f"https://open.spotify.com{parsed.path}"
            if parsed.netloc == "music.apple.com" and re.fullmatch(
                r"/[a-z]{2}/album/(?:[A-Za-z0-9_%.-]+/)?[0-9]{1,20}", parsed.path,
            ):
                tracks = parse_qs(parsed.query, max_num_fields=16).get("i", [])
                suffix = f"?i={tracks[0]}" if len(tracks) == 1 and re.fullmatch(r"[0-9]{1,20}", tracks[0]) else ""
                return f"https://music.apple.com{parsed.path}{suffix}"
            if parsed.netloc == "music.youtube.com" and parsed.path == "/watch":
                videos = parse_qs(parsed.query, max_num_fields=16).get("v", [])
                if len(videos) == 1 and re.fullmatch(r"[A-Za-z0-9_-]{11}", videos[0]):
                    return f"https://music.youtube.com/watch?v={videos[0]}"
    except (ValueError, UnicodeError):
        pass
    raise HTTPException(422, "Use a direct HTTPS track or album link from Spotify, Apple Music, or YouTube Music.")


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
        content = {key: clean_text(getattr(payload.music, key), public_plan=True) for key in ("track", "artist", "album")}
        if not content["track"] or not content["artist"]:
            raise HTTPException(422, "Enter a track and artist.")
        content["link"] = music_link(payload.music.link)
    if payload.kind == "activity":
        if payload.activity not in ACTIVITIES:
            raise HTTPException(422, "Choose a campus activity.")
        content["activity"] = payload.activity
    return text, options, content
