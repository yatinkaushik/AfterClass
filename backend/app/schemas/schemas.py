from uuid import UUID
from zoneinfo import ZoneInfoNotFoundError
from datetime import date, datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


from app.matching.preferences import Attribute, DiscoveryPreferences
from app.schemas.music import MusicShareDraft, MusicTaste, MusicTasteUpdate
from app.services.campus_engagement import campus_timezone


class CampusOut(BaseModel):
    id: int
    slug: str
    name: str
    short_name: str
    email_domain: str
    city: str
    country: str
    spots_json: list[str]
    timezone_name: str = 'Asia/Kolkata'
    is_active: bool

    model_config = {"from_attributes": True}


class CampusCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=3, max_length=180)
    short_name: str = Field(min_length=2, max_length=64)
    email_domain: str = Field(min_length=4, max_length=120)
    city: str = Field(min_length=2, max_length=80)
    country: str = Field(default="India", max_length=80)
    timezone_name: str = Field(default='Asia/Kolkata', min_length=1, max_length=64)
    spots_json: list[str] = Field(default_factory=list)

    @field_validator('timezone_name')
    @classmethod
    def available_timezone(cls, value: str) -> str:
        try:
            campus_timezone(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError('Choose an available IANA timezone.') from error
        return value


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=2, max_length=80)
    handle: str = Field(min_length=3, max_length=48, pattern=r"^[a-zA-Z0-9._]+$")
    campus_slug: str = Field(default="srm-ktr")
    birth_date: date
    age_confirmed_18_plus: bool
    department: str = Field(default="Computer Science", max_length=80)
    degree_level: str = Field(default="B.Tech", max_length=48)
    graduation_year: int = Field(default=2027, ge=2024, le=2035)
    gender: Literal["woman", "man", "non_binary", "prefer_not_to_say"] = "prefer_not_to_say"
    invite_code: Optional[str] = Field(default=None, max_length=64)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("handle")
    @classmethod
    def normalize_handle(cls, v: str) -> str:
        return v.strip().lower()


class LoginRequest(BaseModel):
    email: str
    password: str


class VerifyEmailRequest(BaseModel):
    email: str
    code: Optional[str] = Field(default=None, min_length=4, max_length=12)
    token: Optional[str] = Field(default=None, min_length=12, max_length=128)


class ResendVerificationRequest(BaseModel):
    email: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    code: Optional[str] = Field(default=None, min_length=4, max_length=12)
    token: Optional[str] = Field(default=None, min_length=12, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class PromptItem(BaseModel):
    question: str = Field(min_length=3, max_length=160)
    answer: str = Field(min_length=1, max_length=400)


class PersonalityTraits(BaseModel):
    social_energy: int = Field(default=3, ge=1, le=5)
    spontaneity: int = Field(default=3, ge=1, le=5)
    night_owl: int = Field(default=3, ge=1, le=5)
    deep_talk: int = Field(default=3, ge=1, le=5)
    adventure: int = Field(default=3, ge=1, le=5)


class PhotoStory(BaseModel):
    caption: str = Field(default="", max_length=240)
    prompt: str | None = Field(default=None, max_length=120)


class PollDraft(BaseModel):
    question: str = Field(min_length=3, max_length=160)
    answers: list[str] = Field(min_length=3, max_length=3)


class ProfilePoll(PollDraft):
    id: str


class PollContext(BaseModel):
    question: str
    answer: str


class VoicePrompt(BaseModel):
    id: str
    url: str
    duration_ms: int


class PhotoItem(PhotoStory):
    id: str
    url: str
    thumb_url: str


class DailyAnswerItem(BaseModel):
    question: str
    answer: str
    date: str


class ProfileOut(BaseModel):
    discovery_preferences: DiscoveryPreferences = Field(default_factory=DiscoveryPreferences)
    poll: ProfilePoll | None = None
    voice: VoicePrompt | None = None
    user_id: int
    handle: str
    display_name: str
    pronouns: Optional[str] = None
    gender: str
    interested_in: list[str]
    department: str
    degree_level: str
    graduation_year: int
    bio: str
    intent: str
    prompts: list[PromptItem]
    interests: list[str]
    music_taste: MusicTaste = Field(default_factory=MusicTaste)
    daily_answer: Optional[DailyAnswerItem] = None
    personality: PersonalityTraits
    photos: list[PhotoItem]
    is_incognito: bool
    is_paused: bool = False
    show_department: bool
    hide_graduation_year: bool = False
    exclude_same_department: bool = False
    exclude_same_year: bool = False
    show_online_status: bool = True
    show_read_receipts: bool = True
    secret_crush_opt_in: bool = True
    blind_match_opt_in: bool = False
    min_age: int = 18
    max_age: int = 99
    onboarding_completed: bool = True
    photo_verified: bool = False
    campus: CampusOut
    age: int
    is_verified: bool
    is_admin: bool


class ProfileUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    pronouns: Optional[str] = Field(default=None, max_length=32)
    gender: Optional[Literal["woman", "man", "non_binary", "prefer_not_to_say"]] = None
    interested_in: Optional[list[str]] = None
    min_age: Optional[int] = Field(default=None, ge=18, le=99)
    max_age: Optional[int] = Field(default=None, ge=18, le=99)
    department: Optional[str] = Field(default=None, max_length=80)
    degree_level: Optional[str] = Field(default=None, max_length=48)
    graduation_year: Optional[int] = Field(default=None, ge=2024, le=2035)
    bio: Optional[str] = Field(default=None, max_length=500)
    intent: Optional[Literal["dating", "friends", "activity_partner", "open_to_anything"]] = None
    prompts: Optional[list[PromptItem]] = None
    interests: Optional[list[str]] = None
    music_taste: Optional[MusicTasteUpdate] = None
    personality: Optional[PersonalityTraits] = None
    is_incognito: Optional[bool] = None
    is_paused: Optional[bool] = None
    show_department: Optional[bool] = None
    hide_graduation_year: Optional[bool] = None
    exclude_same_department: Optional[bool] = None
    exclude_same_year: Optional[bool] = None
    show_online_status: Optional[bool] = None
    show_read_receipts: Optional[bool] = None
    secret_crush_opt_in: Optional[bool] = None
    blind_match_opt_in: Optional[bool] = None
    onboarding_completed: Optional[bool] = None


class OnboardingOut(ProfileOut):
    birth_date: date
    step: int
    min_age: int
    max_age: int


class OnboardingUpdate(ProfileUpdate):
    step: int = Field(ge=1, le=7)
    advance: bool = True
    adult_acknowledged: bool = False
    min_age: int | None = Field(default=None, ge=18, le=99)
    max_age: int | None = Field(default=None, ge=18, le=99)


class PhotoOrder(BaseModel):
    photo_ids: list[str] = Field(max_length=6)


class DiscoveryCardOut(BaseModel):
    attributes: dict[Attribute, list[str]] = Field(default_factory=dict)
    poll: ProfilePoll | None = None
    voice: VoicePrompt | None = None
    poll_context: PollContext | None = None
    user_id: int
    handle: str
    display_name: str
    pronouns: Optional[str] = None
    age: int
    gender: str
    department: Optional[str]
    degree_level: str
    graduation_year: Optional[int]
    bio: str
    intent: str
    prompts: list[PromptItem]
    interests: list[str]
    music_taste: MusicTaste = Field(default_factory=MusicTaste)
    daily_answer: Optional[DailyAnswerItem] = None
    photos: list[PhotoItem]
    campus_name: str
    photo_verified: bool = False
    compatibility_reasons: list[str]
    shared_interests: list[str] = Field(default_factory=list)
    shared_music: list[str] = Field(default_factory=list)
    liked_you_note: Optional[str] = None
    liked_item_type: Optional[str] = None
    liked_item_ref: Optional[str] = None



class LikeCardOut(DiscoveryCardOut):
    interaction_kind: Literal["like", "super_note"] | None = None
    activity_at: datetime
    unread: bool = False
    match_id: int | None = None


class WeeklyPickOut(BaseModel):
    week_start: date
    next_refresh_at: datetime
    card: DiscoveryCardOut | None = None
    decision: Literal["like", "pass"] | None = None
    reason: str | None = None


Collection = Literal["for-you", "most-compatible", "standouts", "same-frequency",
                     "common-ground", "new-faces", "second-chance"]


class DiscoveryPageOut(BaseModel):
    cards: list[DiscoveryCardOut] = Field(default_factory=list)
    next_cursor: str | None = None
    refresh_at: datetime
    day: date
    has_dealbreakers: bool = False


class SwipeRequest(BaseModel):
    collection: Collection | None = None
    daily_period: date | None = None
    browse_intent: Literal["friends", "activity_partner"] | None = None
    target_user_id: int
    require_incoming: bool = False
    weekly_period: date | None = None
    action: Literal["like", "pass", "super_note"]
    note: Optional[str] = Field(default=None, max_length=280)
    liked_item_type: Optional[Literal["photo", "prompt", "profile", "daily_answer", "poll", "moment"]] = None
    liked_item_ref: Optional[str] = Field(default=None, max_length=160)
    confirm_moment_interest: bool = Field(default=False, strict=True)


class SwipeResultOut(BaseModel):
    matched: bool
    new_match: bool = False
    match_id: Optional[int] = None
    compatibility_score: Optional[int] = None


class MatchUserPreview(BaseModel):
    user_id: int
    handle: str
    display_name: str
    department: Optional[str]
    graduation_year: Optional[int]
    intent: str
    photos: list[PhotoItem]


class MatchOut(BaseModel):
    id: int
    origin: str
    compatibility_score: int
    created_at: datetime
    other_user: MatchUserPreview
    last_message: Optional[str] = None
    last_message_at: Optional[datetime] = None
    unread_count: int = 0
    shared_interests: list[str] = Field(default_factory=list)
    shared_music: list[str] = Field(default_factory=list)
    muted: bool = False
    archived: bool = False
    marked_unread: bool = False
    reminder_hours: int | None = None


class SecretCrushCreate(BaseModel):
    target_handle: str = Field(min_length=3, max_length=48, pattern=r"^[a-z0-9._]+$")

    @field_validator("target_handle", mode="before")
    @classmethod
    def clean_handle(cls, v: str) -> str:
        return v.strip().removeprefix("@").lower() if isinstance(v, str) else v


class SecretCrushPreview(BaseModel):
    handle: str
    display_name: str
    photo_url: str | None = None


class SecretCrushOut(BaseModel):
    id: int
    target_handle: str
    is_revealed: bool
    revealed_at: Optional[datetime]
    created_at: datetime
    matched_user: SecretCrushPreview | None = None
    match_id: Optional[int] = None
    new_reveal: bool = False


class ActivityCreate(BaseModel):
    title: str = Field(min_length=4, max_length=120)
    description: str = Field(min_length=8, max_length=600)
    category: Literal["coffee", "sports", "study", "music", "food", "gaming", "explore", "events", "creative", "casual", "other"]
    spot: str = Field(min_length=2, max_length=100)
    scheduled_for: datetime
    max_participants: int = Field(default=4, ge=2, le=20)


class ActivityParticipantOut(BaseModel):
    user_id: int
    display_name: str
    photos: list[PhotoItem]


class ActivityOut(BaseModel):
    id: int
    title: str
    description: str
    category: str
    spot: str
    scheduled_for: datetime
    max_participants: int
    status: str
    created_at: datetime
    creator: ActivityParticipantOut
    participants: list[ActivityParticipantOut]
    participant_count: int
    is_host: bool
    is_joined: bool


class JoinActivityRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=200)


class BlindMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=1000)
    client_id: UUID | None = None


class MessageCreate(BaseModel):
    client_id: UUID | None = None
    content: str = Field(min_length=1, max_length=2000)
    message_type: Literal["text", "icebreaker"] = "text"
    reply_to_id: int | None = Field(default=None, gt=0, le=2**63 - 1)
    opening_move_id: UUID | None = None
    moment_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    music: MusicShareDraft | None = None


class MomentContext(BaseModel):
    id: str | None = None
    expires_at: datetime | None = None


class MessageQuote(BaseModel):
    id: int
    sender_id: int | None = None
    content: str | None = None
    message_type: str | None = None


class ProfileMessageContext(BaseModel):
    kind: Literal["photo", "prompt"]
    label: str
    image_url: str | None = None
    unavailable: bool = False


class MessageOut(BaseModel):
    client_id: str | None = None
    id: int
    match_id: int
    sender_id: int
    content: str
    message_type: str
    is_read: bool
    created_at: datetime
    edited_at: datetime | None = None
    withdrawn: bool = False
    voice_url: str | None = None
    duration_ms: int | None = None
    reply: MessageQuote | None = None
    opening_question: str | None = None
    moment_context: MomentContext | None = None
    profile_context: ProfileMessageContext | None = None
    music: dict | None = None
    reactions: dict[str, int] = Field(default_factory=dict)
    my_reaction: str | None = None
    can_edit: bool = False
    can_withdraw: bool = False


class NotificationOut(BaseModel):
    id: int
    type: str
    title: str
    body: str
    link: Optional[str]
    is_read: bool
    created_at: datetime
    expires_at: datetime | None = None


class ReportDetails(BaseModel):
    category: Literal[
        "harassment",
        "impersonation",
        "threats",
        "unwanted_sexual_content",
        "fake_profile",
        "underage",
        "spam",
        "inappropriate_content",
        "bullying",
        "discrimination",
        "private_information",
        "unsafe_activity",
        "other",
    ]
    details: str = Field(min_length=5, max_length=1000)


class ReportCreate(ReportDetails):
    reported_user_id: int
    voice_id: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')


class ReportOut(BaseModel):
    voice_id: str | None = None
    chat_audio: bool = False
    chat_excerpt: str | None = None
    pair_photo: bool = False
    moment_evidence: dict | None = None
    moment_photo: bool = False
    can_remove_moment: bool = False
    id: int
    reporter_id: int
    reported_user_id: int
    reported_handle: str
    category: str
    details: str
    status: str
    admin_notes: Optional[str]
    created_at: datetime
    resolved_at: Optional[datetime]


class ReportResolveRequest(BaseModel):
    remove_voice: bool = False
    remove_pair_photo: bool = False
    moment_action: Literal["restrict", "remove"] | None = None
    status: Literal["reviewed", "action_taken", "dismissed"]
    suspend_user: bool = False
    admin_notes: Optional[str] = Field(default=None, max_length=500)


class AdminStatsOut(BaseModel):
    total_users: int
    verified_users: int
    active_matches: int
    secret_crushes: int
    mutual_crushes: int
    open_activities: int
    pending_reports: int
    campuses_count: int
