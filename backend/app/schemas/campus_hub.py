from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl
from app.schemas.music import MusicShareDraft

ListingKind = Literal["availability", "study"]
Intention = Literal["friendship", "dating", "either"]
ActivityName = Literal["coffee", "lunch", "walk", "music", "gym", "sports", "movie",
                       "exploring", "conversation", "study", "placement"]
Window = Literal["now", "lunch", "after_class", "evening", "tomorrow", "weekend", "custom"]
StudyTopic = Literal["dsa", "placement", "exams", "programming", "projects", "hackathons", "languages", "general"]
EventCategory = Literal["culture", "technical", "club", "workshop", "hackathon", "sports", "concert", "competition", "social"]


class AvailabilityDraft(BaseModel):
    activities: list[ActivityName] = Field(min_length=1, max_length=5)
    window: Window
    intention: Intention
    description: str = Field(default="", max_length=200)
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class StudyDraft(BaseModel):
    topic: StudyTopic
    subjects: str = Field(default="", max_length=120)
    skills: str = Field(default="", max_length=120)
    goals: str = Field(default="", max_length=200)
    cadence: Literal["once", "recurring"]


class EventDraft(BaseModel):
    title: str = Field(min_length=4, max_length=100)
    description: str = Field(min_length=8, max_length=800)
    category: EventCategory
    venue: str = Field(min_length=2, max_length=160)
    official_url: HttpUrl | None = None
    starts_at: datetime
    ends_at: datetime


class InterestDraft(BaseModel):
    discoverable: bool = False
    intention: Intention


class RequestDraft(BaseModel):
    target_user_id: int = Field(gt=0)
    kind: Literal["availability", "study", "event"]
    event_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    activity: ActivityName | None = None
    intention: Literal["friendship", "dating"] = "friendship"
    intro: str = Field(default="", max_length=240)


class CampusMessageDraft(BaseModel):
    client_id: str = Field(min_length=8, max_length=36, pattern=r"^[a-zA-Z0-9_-]+$")
    content: str = Field(min_length=1, max_length=1000)
    moment_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    music: MusicShareDraft | None = None
