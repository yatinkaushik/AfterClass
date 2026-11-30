from dataclasses import dataclass
from hashlib import blake2b

from app.core.config import settings
from app.matching.preferences import normalize, preference_matches, public_attributes
from app.models import Profile


WEIGHTS = {
    "intent": 7, "interests": 4, "music": 3, "lifestyle": 2,
    "preferred": 3, "content": 1, "rotation": 4, "freshness": 2,
}


def weight(key: str) -> float:
    return max(0, min(50, settings.DISCOVERY_RANKING_WEIGHTS.get(key, WEIGHTS[key])))


def rotation_value(*parts: object) -> int:
    data = ":".join(map(str, parts)).encode()
    return int.from_bytes(blake2b(data, digest_size=8).digest(), "big")


def music_categories(profile: Profile) -> dict[str, list[str]]:
    taste = profile.music_taste_json or {}
    return {"artists": taste.get("artists") or [], "genres": taste.get("genres") or [],
            "tracks": [taste.get("anthem") or ""]}


def shared_music_taste(me: Profile, other: Profile) -> list[tuple[str, str]]:
    mine, theirs = music_categories(me), music_categories(other)
    result = []
    for kind, entries in theirs.items():
        owned = {entry.strip().casefold() for entry in mine[kind] if entry.strip()}
        shared = {entry.strip().casefold(): entry.strip() for entry in entries if entry.strip().casefold() in owned}
        result.extend((kind, value) for value in list(shared.values())[:3])
    return result


@dataclass
class RecommendationSignals:
    reasons: list[str]
    interests: list[str]
    music: list[tuple[str, str]]
    ambitions: bool
    content: int
    score: float


def recommendation_signals(me: Profile, other: Profile) -> RecommendationSignals:
    mine, theirs = public_attributes(me), public_attributes(other)

    def overlap(key: str) -> list[str]:
        chosen = normalize(mine.get(key, []))
        return sorted({value for value in theirs.get(key, []) if value.strip().casefold() in chosen}, key=str.casefold)

    interests = overlap("hobbies")
    music = shared_music_taste(me, other)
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
    labels = {"artists": "Shared favourite artist", "genres": "Shared favourite genre", "tracks": "Shared favourite track"}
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
             + weight("music") * min(len(music), 4) + weight("lifestyle") * min(lifestyle + bool(ambitions), 5)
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
