from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.models.feature_flags import FeatureOverride
from app.security.deps import get_current_verified_user


FEATURES = {
    "standouts": ("Standouts", ()),
    "weekly_pick": ("Weekly Pick", ()),
    "blind_match": ("Blind Match", ()),
    "games": ("Interactive games", ()),
    "daily_question": ("Daily Question", ()),
    "extra_collections": ("Common Ground, New Faces and Second Chance", ()),
    "music_chemistry": ("Music Chemistry", ()),
    "same_frequency": ("Same Frequency", ("music_chemistry",)),
    "pass_the_aux": ("Pass the Aux", ("music_chemistry",)),
    "playlists": ("Collaborative playlists", ("music_chemistry",)),
    "date_planning": ("Collaborative date planning", ()),
    "date_roulette": ("Date Roulette", ("date_planning",)),
    "date_bucket_list": ("Date Bucket List", ("date_planning", "date_roulette")),
    "date_reflections": ("Private post-date reflections", ("date_planning",)),
    "campus_date_ideas": ("Campus Date Ideas", ()),
    "double_dates": ("Double Dates", ()),
    "campus_moments": ("Campus Moments", ()),
    "campus_events": ("Campus Events", ()),
    "study_buddy": ("Study Buddy", ()),
    "hangouts": ("Hangouts", ()),
    "free_after_class": ("Free After Class", ()),
}

PRESETS = {}
included: set[str] = set()
for name, keys in (
    ("Launch V1", ()),
    ("Icebreakers and Games", ("games", "daily_question", "blind_match")),
    ("Music Experiences", ("music_chemistry", "same_frequency", "pass_the_aux", "playlists")),
    ("Dating Experiences", ("date_planning", "date_roulette", "date_bucket_list", "date_reflections",
                             "campus_date_ideas", "double_dates", "standouts", "weekly_pick", "extra_collections")),
    ("Campus Ecosystem", ("campus_moments", "campus_events", "study_buddy", "hangouts", "free_after_class")),
    ("Full Experience", tuple(FEATURES)),
):
    included.update(keys)
    PRESETS[name] = dict.fromkeys(FEATURES, False) | dict.fromkeys(sorted(included), True)

DEFAULTS = PRESETS["Launch V1"]

CAMPUS_KINDS = {"availability": "free_after_class", "study": "study_buddy", "event": "campus_events"}
GAME_KINDS = {"aux": "pass_the_aux", "date": "date_planning", "roulette": "date_roulette"}
COLLECTIONS = {"standouts": "standouts", "same-frequency": "same_frequency", "common-ground": "extra_collections",
               "new-faces": "extra_collections", "second-chance": "extra_collections"}
GAME_OPTIONS = ("games", "pass_the_aux", "date_planning", "date_roulette")


def effective(configured: dict[str, bool]) -> dict[str, bool]:
    result: dict[str, bool] = {}
    for key, (_, dependencies) in FEATURES.items():
        result[key] = configured.get(key, False) and all(result[dependency] for dependency in dependencies)
    return result


def configurations(db: Session, campus_id: int) -> tuple[dict[str, bool], dict[str, bool]]:
    rows = db.query(FeatureOverride).filter(FeatureOverride.scope_id.in_((0, campus_id))).all()
    global_flags = {row.feature: row.enabled for row in rows if row.scope_id == 0 and row.feature in FEATURES}
    campus_flags = {row.feature: row.enabled for row in rows if row.scope_id == campus_id and campus_id and row.feature in FEATURES}
    return global_flags, campus_flags


def availability(db: Session, campus_id: int) -> dict[str, bool]:
    global_flags, campus_flags = configurations(db, campus_id)
    return effective(DEFAULTS | global_flags | campus_flags)


def require(flags: dict[str, bool], *keys: str, any_of: bool = False) -> None:
    check = any if any_of else all
    if not check(flags.get(key, False) for key in keys):
        raise HTTPException(404, "This feature is unavailable.")


def feature_gate(*keys: str, any_of: bool = False):
    def gate(user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
        require(availability(db, user.campus_id), *keys, any_of=any_of)
    return Depends(gate)


def allowed_game_kinds(flags: dict[str, bool], kinds) -> list[str]:
    return [kind for kind in kinds if flags[GAME_KINDS.get(kind, "games")]]
