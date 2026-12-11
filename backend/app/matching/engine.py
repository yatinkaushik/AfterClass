from dataclasses import dataclass
from hashlib import blake2b

from app.core.config import settings
from app.matching.preferences import normalize, preference_matches, public_attributes
from app.models import Profile
from app.schemas.music import music_key


WEIGHTS = {
    "intent": 7, "interests": 4, "music": 3, "lifestyle": 2,
    "preferred": 3, "content": 1, "rotation": 4, "freshness": 2,
}


def weight(key: str) -> float:
    return max(0, min(50, settings.DISCOVERY_RANKING_WEIGHTS.get(key, WEIGHTS[key])))


def rotation_value(*parts: object) -> int:
    data = ":".join(map(str, parts)).encode()
    return int.from_bytes(blake2b(data, digest_size=8).digest(), "big")


def music_categories(profile: Profile) -> dict[str, dict[str | tuple[str, str], str]]:
    taste = profile.music_taste_json or {}
    if not taste.get("visible", True):
        return {}
    interests = [value for value in public_attributes(profile).get("hobbies", [])
                 if music_key(value) in {"music", "live music", "concerts", "singing", "karaoke", "music production",
                                         "guitar", "piano", "drumming", "songwriting"}]

    def labels(values: list[str]) -> dict[str, str]:
        return {music_key(value): value.strip() for value in values if value.strip()}

    def recordings(items: list[dict]) -> dict[tuple[str, str], str]:
        return {(music_key(item["title"]), music_key(item["artist"])): f"{item['title']} · {item['artist']}"
                for item in items}

    return {
        "artists": labels(taste.get("artists") or []), "genres": labels(taste.get("genres") or []),
        "tracks": recordings(taste.get("songs") or []), "albums": recordings(taste.get("albums") or []),
        "legacy": labels([taste.get("anthem") or ""]), "experiences": labels(interests),
    }


def shared_music_taste(me: Profile, other: Profile) -> list[tuple[str, str]]:
    mine, theirs = music_categories(me), music_categories(other)
    result = []
    for kind, entries in theirs.items():
        owned = mine.get(kind, {})
        shared = [label for key, label in entries.items() if key in owned]
        result.extend((kind, label) for label in shared[:3])
    return result


@dataclass
class RecommendationSignals:
    reasons: list[str]
    interests: list[str]
    music: list[tuple[str, str]]
    ambitions: bool
    content: int
    score: float


def recommendation_signals(me: Profile, other: Profile, *, include_music: bool = True) -> RecommendationSignals:
    mine, theirs = public_attributes(me), public_attributes(other)

    def overlap(key: str) -> list[str]:
        chosen = normalize(mine.get(key, []))
        return sorted({value for value in theirs.get(key, []) if value.strip().casefold() in chosen}, key=str.casefold)

    interests = overlap("hobbies")
    music = shared_music_taste(me, other) if include_music else []
    ambitions = overlap("ambitions")
    shared_intent = overlap("intent")
    intents = {
        "dating": "You are both looking to date.",
        "friends": "You are both looking for friendship.",
        "activity_partner": "You both want an activity partner.",
    }
    reasons = [intents[item] for item in shared_intent if item in intents]
    if interests:
        reasons.append(f"Shared interests: {', '.join(interests[:3])}")
    labels = {"artists": "Shared favourite artist", "genres": "Shared favourite genre", "tracks": "Shared favourite track",
              "legacy": "Shared anthem", "albums": "Shared favourite album", "experiences": "Shared music interest"}
    reasons.extend(f"{labels[kind]}: {item}" for kind, item in music[:2])
    if ambitions:
        reasons.append(f"Shared ambitions: {', '.join(ambitions[:2])}")

    lifestyle = 0
    for key, label in (("communication", "Communication style"), ("languages", "Languages"),
                       ("food", "Food preferences"), ("social_energy", "Social energy"),
                       ("first_date", "First-date ideas"), ("region", "Region"),
                       ("smoking", "Smoking preferences"), ("drinking", "Drinking preferences")):
        common = overlap(key)
        if common:
            lifestyle += 1
            reasons.append(f"{label} in common: {', '.join(common[:2])}")

    answers = {item["answer"].strip().casefold() for item in other.prompts_json or []
               if len(item["answer"].split()) >= 5}
    stories = sum(bool(photo.get("caption") or photo.get("prompt")) for photo in other.photos_json or [])
    content = min(len(answers), 3) + min(stories, 2) + bool(other.bio.strip()) + bool(theirs.get("hobbies"))
    preferred = sum(preference_matches(me, theirs, "preferred")) + sum(preference_matches(other, mine, "preferred"))
    score = (weight("intent") * len(shared_intent) + weight("interests") * min(len(interests), 5)
             + weight("lifestyle") * min(lifestyle + bool(ambitions), 5)
             + weight("preferred") * min(preferred, 6) + weight("content") * content)
    return RecommendationSignals(reasons, interests, music, bool(ambitions), content, score)


def compute_compatibility(me: Profile, other: Profile) -> tuple[int, list[str]]:
    """Keep the legacy match score for stored matches. Discovery uses its own ranking signals."""
    signals = recommendation_signals(me, other)
    # Existing users can still use their five-axis values for internal compatibility.
    mine, theirs = me.personality_json or {}, other.personality_json or {}
    traits = ("social_energy", "spontaneity", "night_owl", "deep_talk", "adventure")
    points = sum(10 - 2.5 * abs(mine[key] - theirs[key]) for key in traits if key in mine and key in theirs)
    raw_score = round(points + signals.score)
    reasons = signals.reasons or ["No shared profile details listed yet."]
    return min(99, max(0, raw_score)), reasons
