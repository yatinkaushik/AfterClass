"""Examples for fresh fictional development databases."""
from datetime import timedelta
from io import BytesIO
from uuid import uuid4

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from app.models import Match, User
from app.models.moments import Moment, MomentAudience, MomentMedia, MomentOption, MomentPreference, MomentReaction, MomentViewerState
from app.services.chat import send_digest
from app.services.media import compact_webp


def fictional_campus_postcard() -> bytes:
    image = Image.new("RGB", (900, 540), "#403054")
    draw = ImageDraw.Draw(image)
    draw.ellipse((595, 38, 785, 228), fill="#F1BAAD")
    draw.polygon([(0, 352), (245, 185), (484, 324), (660, 220), (900, 395), (900, 540), (0, 540)], fill="#703F69")
    draw.polygon([(0, 418), (200, 349), (460, 470), (720, 378), (900, 442), (900, 540), (0, 540)], fill="#A86C89")
    draw.rounded_rectangle((160, 228, 344, 407), radius=8, fill="#2B2638")
    draw.rectangle((232, 321, 270, 407), fill="#DDA5A3")
    for x in (185, 238, 292):
        draw.rounded_rectangle((x, 253, x + 25, 289), radius=6, fill="#F4CA9C")
    with BytesIO() as data:
        image.save(data, "PNG")
        return compact_webp(data.getvalue(), large_image_error="Demo postcard is too large.")


def seed_moment_examples(db: Session, meera: User, aarav: User, match: Match, now) -> None:
    def add(author: User, kind: str, category: str, text: str, audience: str, minutes: int, content=None, expired=False):
        created = now - timedelta(days=2) if expired else now - timedelta(minutes=minutes)
        expiration = created + timedelta(hours=24)
        row = Moment(id=uuid4().hex, author_id=author.id, campus_id=author.campus_id, client_id=str(uuid4()),
                     digest=send_digest(text, "fictional-moment", None), kind=kind, audience=audience, category=category,
                     status="expired" if expired else "active", text=text, content=content or {}, created_at=created,
                     expires_at=expiration, closed_at=expiration if expired else None)
        db.add(row)
        db.flush()
        return row

    thought = add(meera, "text", "Campus life", "Fictional demo · What's one small thing that made your week better?", "matches", 8)
    photo = add(meera, "photo", "Creative", "Fictional demo · I made this little postcard after lectures.", "selected", 14)
    db.add(MomentAudience(moment_id=photo.id, user_id=aarav.id, match_id=match.id))
    image = fictional_campus_postcard()
    db.add(MomentMedia(id=uuid4().hex, moment_id=photo.id, owner_id=meera.id, image=image, byte_count=len(image),
                       expires_at=photo.expires_at))
    poll = add(meera, "poll", "Food", "Fictional demo · What should the next snack run be?", "campus", 23)
    db.add_all(MomentOption(moment_id=poll.id, position=pos, label=label)
               for pos, label in enumerate(("Samosas", "Dosa", "Cold coffee")))
    add(meera, "music", "Music", "Fictional demo · A track for the walk back.", "campus", 36,
        {"track": "After the Rain", "artist": "Paper Monsoon", "album": "Fictional demo track", "link": ""})
    add(aarav, "activity", "Sports", "Fictional demo · Anyone have tips for learning badminton doubles?",
        "matches", 46, {"activity": "Badminton"})
    add(aarav, "text", "Study", "Fictional demo · Finished my revision checklist.", "matches", 0, expired=True)
    db.add(MomentPreference(user_id=aarav.id, archive=True))
    db.add(MomentViewerState(user_id=aarav.id, moment_id=photo.id, saved=True, seen=True))
    db.add(MomentReaction(user_id=aarav.id, moment_id=thought.id, value="heart", notified=True))
