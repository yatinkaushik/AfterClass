from app.models import Profile


TRAIT_LABELS = {
    "social_energy": ("introverted recharge", "social butterfly"),
    "spontaneity": ("planner at heart", "spontaneous explorer"),
    "night_owl": ("early riser", "late-night owl"),
    "deep_talk": ("light & playful", "deep 2 AM talks"),
    "adventure": ("cozy campus routine", "always up for a trip"),
}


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


def compute_compatibility(me: Profile, other: Profile) -> tuple[int, list[str]]:
    """
    Compute personality-based compatibility (0-99) for internal ranking and human-readable reasons.
    """
    reasons: list[str] = []

    # 1. Personality 5-axis similarity (0..50 pts)
    my_traits = me.personality_json or {}
    other_traits = other.personality_json or {}
    trait_diffs: list[tuple[str, int, int]] = []
    total_diff = 0
    keys = ["social_energy", "spontaneity", "night_owl", "deep_talk", "adventure"]
    for k in keys:
        v1 = int(my_traits.get(k, 3))
        v2 = int(other_traits.get(k, 3))
        diff = abs(v1 - v2)
        total_diff += diff
        trait_diffs.append((k, diff, (v1 + v2) // 2))

    # Max diff across 5 traits is 20
    personality_pts = max(0.0, 50.0 * (1.0 - (total_diff / 20.0)))

    # Pick strongest shared trait for reason
    trait_diffs.sort(key=lambda x: x[1])
    best_trait, best_diff, avg_val = trait_diffs[0]
    if best_diff <= 1 and avg_val != 3:
        low_lbl, high_lbl = TRAIT_LABELS[best_trait]
        reasons.append(f"Similar vibe: {high_lbl if avg_val >= 3 else low_lbl}")

    # 2. Shared interests (0..30 pts)
    my_interests = {i.strip().lower() for i in (me.interests_json or []) if i.strip()}
    other_interests = {i.strip().lower() for i in (other.interests_json or []) if i.strip()}
    shared = sorted(my_interests & other_interests)
    if shared:
        overlap_ratio = len(shared) / max(1, min(len(my_interests), len(other_interests), 5))
        interest_pts = min(30.0, overlap_ratio * 30.0)
        pretty = ", ".join(s.title() for s in shared[:3])
        reasons.append(f"Shared interests: {pretty}")
    else:
        interest_pts = 8.0

    # 3. Intent alignment (0..12 pts)
    if me.intent == other.intent:
        intent_pts = 12.0
        if me.intent != "open_to_anything":
            reasons.append(f"Both looking for {me.intent.replace('_', ' ')}")
    elif "open_to_anything" in (me.intent, other.intent):
        intent_pts = 9.0
        reasons.append("One of you is open to different kinds of connections")
    else:
        intent_pts = 4.0

    shared_music = shared_music_taste(me, other)
    music_labels = {"artists": "Shared favourite artist", "genres": "Shared favourite genre", "tracks": "Shared favourite track"}
    for kind, item in shared_music[:3]:
        reasons.append(f"{music_labels[kind]}: {item}")

    if not reasons:
        reasons.append("You have no listed interests or music in common yet")
    raw_score = round(personality_pts + interest_pts + intent_pts + (4.0 if shared_music else 0.0))
    return min(99, max(0, raw_score)), reasons
