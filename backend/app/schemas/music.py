"""Shared metadata for tracks and voluntarily disclosed music preferences."""
from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, computed_field, field_validator

from app.moderation.guardrails import check_text_safety

ShortLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
MUSIC_PROMPTS = {
    "describes-me": "A song that describes me",
    "late-night": "My favourite late-night song",
    "always": "An artist I could listen to forever",
    "opinion": "My unpopular music opinion",
    "first-listen": "A song I wish I could hear for the first time again",
    "lineup": "My dream concert lineup",
}


def music_key(label: str) -> str:
    return " ".join(normalize("NFKC", label).casefold().split())


def validate_music_text(value: str) -> str:
    text = value.strip()
    ok, reason = check_text_safety(text)
    if not ok:
        raise ValueError(reason)
    if any(ord(char) < 32 and char != "\n" for char in text):
        raise ValueError("Remove unsupported control characters.")
    return text


class MusicTitle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: ShortLabel
    artist: ShortLabel

    @field_validator("title", "artist")
    @classmethod
    def safe_label(cls, value: str) -> str:
        return validate_music_text(value)


class MusicPrompt(BaseModel):
    key: Literal["describes-me", "late-night", "always", "opinion", "first-listen", "lineup"]
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=220)]

    @computed_field
    @property
    def question(self) -> str:
        return MUSIC_PROMPTS[self.key]

    @field_validator("answer")
    @classmethod
    def safe_answer(cls, value: str) -> str:
        return validate_music_text(value)


class MusicTaste(BaseModel):
    artists: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)
    anthem: str = ""
    songs: list[MusicTitle] = Field(default_factory=list)
    albums: list[MusicTitle] = Field(default_factory=list)
    current: MusicTitle | None = None
    concerts: list[str] = Field(default_factory=list)
    prompts: list[MusicPrompt] = Field(default_factory=list)
    visible: bool = True


class MusicTasteUpdate(MusicTaste):
    artists: list[ShortLabel] = Field(default_factory=list, max_length=12)
    genres: list[ShortLabel] = Field(default_factory=list, max_length=12)
    anthem: str = Field(default="", max_length=160)
    songs: list[MusicTitle] = Field(default_factory=list, max_length=12)
    albums: list[MusicTitle] = Field(default_factory=list, max_length=12)
    current: MusicTitle | None = None
    concerts: list[ShortLabel] = Field(default_factory=list, max_length=6)
    prompts: list[MusicPrompt] = Field(default_factory=list, max_length=3)
    visible: bool = Field(default=True, strict=True)

    @field_validator("artists", "genres", "concerts")
    @classmethod
    def labels(cls, values: list[str]) -> list[str]:
        return list({music_key(text): text for value in values if (text := validate_music_text(value))}.values())

    @field_validator("anthem")
    @classmethod
    def safe_anthem(cls, value: str) -> str:
        return validate_music_text(value)

    @field_validator("songs", "albums")
    @classmethod
    def recordings(cls, values: list[MusicTitle]) -> list[MusicTitle]:
        return list({(music_key(value.title), music_key(value.artist)): value for value in values}.values())

    @field_validator("prompts")
    @classmethod
    def prompt_keys(cls, values: list[MusicPrompt]) -> list[MusicPrompt]:
        if len({entry.key for entry in values}) != len(values):
            raise ValueError("Choose a different question for each music prompt.")
        return values


def public_music(taste: dict | None) -> MusicTaste:
    return MusicTaste(**(taste or {})) if (taste or {}).get("visible", True) else MusicTaste()


class MusicMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    track: ShortLabel
    artist: ShortLabel
    album: str = Field(default="", max_length=100)
    link: str = Field(default="", max_length=500)


class TrackDraft(MusicMetadata):
    edition: str = Field(default="", max_length=72)
    note: str = Field(default="", max_length=240)


class MusicShareDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    track: TrackDraft | None = None
    playlist_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    aux_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
