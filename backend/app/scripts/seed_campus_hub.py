from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Campus, Profile, User
from app.models.campus_hub import CampusEvent, CampusListing, EventInterest


def seed_campus_hub(db: Session, identities: dict[str, str]) -> int:
    """Enrich only accounts proven to be part of the fictional demo roster."""
    campus = db.query(Campus).filter_by(slug="srm-ktr").first()
    if campus is None:
        return 0
    now = datetime.now(timezone.utc)
    host_avatar = "demo_aarav_v2"
    host_emails = [email for email, avatar_id in identities.items() if avatar_id == host_avatar]
    hosts = db.query(Profile).join(User).filter(User.campus_id == campus.id, User.email.in_(host_emails)).all()
    if not any(photo["id"] == host_avatar for host in hosts for photo in host.photos_json or []):
        return 0
    examples = (
        ("e8300000000000000000000000000001", "Fictional campus music evening", "concert", "published", 2),
        ("e8300000000000000000000000000002", "Fictional design club workshop", "workshop", "published", 4),
        ("e8300000000000000000000000000003", "Fictional inter-club quiz", "competition", "cancelled", 3),
        ("e8300000000000000000000000000004", "Fictional code and coffee", "hackathon", "published", -3),
    )
    if not db.get(CampusEvent, examples[0][0]):
        for event_id, title, category, status, relative in examples:
            start = now + timedelta(days=relative)
            if not db.get(CampusEvent, event_id):
                db.add(CampusEvent(
                    id=event_id, campus_id=campus.id, title=title, category=category, status=status,
                    venue=(campus.spots_json or ["Campus main hall"])[0],
                    description="Fictional demo event for exploring the Campus Hub. This is not a real campus listing.",
                    starts_at=start, ends_at=start + timedelta(hours=3), fictional=True,
                ))
    db.flush()
    updated = 0
    kinds = ("coffee", "walk", "sports", "music", "study", "placement", "conversation")
    topics = ("dsa", "placement", "exams", "programming", "projects", "hackathons", "languages", "general")
    for index, (email, avatar_id) in enumerate(identities.items()):
        profile = db.query(Profile).join(User).filter(User.email == email, User.campus_id == campus.id).first()
        if not profile or not any(photo["id"] == avatar_id for photo in profile.photos_json or []):
            continue
        metadata = profile.personality_json or {}
        if metadata.get("_campus_hub_demo_seeded"):
            continue
        if not profile.is_incognito and not profile.is_paused:
            if index % 3 != 0 and not db.get(CampusListing, (profile.user_id, "availability")):
                starts = now.replace(hour=12, minute=30, second=0, microsecond=0) + timedelta(days=1)
                db.add(CampusListing(
                    user_id=profile.user_id, kind="availability", starts_at=starts,
                    expires_at=starts + timedelta(hours=3),
                    details={"activities": [kinds[index % len(kinds)]], "window": "tomorrow",
                             "intention": ("friendship", "either", "dating")[index % 3],
                             "description": "A little time to do something after class."},
                ))
            if index % 4 != 0 and not db.get(CampusListing, (profile.user_id, "study")):
                db.add(CampusListing(
                    user_id=profile.user_id, kind="study", starts_at=now, expires_at=now + timedelta(days=14),
                    details={"topic": topics[index % len(topics)], "subjects": "Campus coursework",
                             "skills": "", "goals": "Share notes and make a plan for the next topic.",
                             "cadence": "recurring" if index % 2 else "once"},
                ))
            if index % 3 != 0 and not db.get(EventInterest, (examples[0][0], profile.user_id)):
                db.add(EventInterest(event_id=examples[0][0], user_id=profile.user_id,
                                     discoverable=index % 4 != 0, intention="friendship" if index % 2 else "either"))
        profile.personality_json = {**metadata, "_campus_hub_demo_seeded": 1}
        updated += 1
    return updated
