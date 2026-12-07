"""Music and date examples for a newly seeded fictional development database."""
from datetime import timedelta
from uuid import uuid4

from app.models.experiences import DateBucketChoice, DateBucketItem, DateReflection, PlaylistTrack, SharedPlaylist
from app.models.games import Game
from app.schemas.music import music_key
from app.services.date_ideas import IDEAS
from app.services.experience_games import suggest_date
from app.services.experiences import signature
from app.services.game_content import snapshot
from app.services.game_play import close_game, record
from app.services.music_content import track_key


def seed_experiences(db, current_match, archived_match, first, second, now):
    artist = "The Courtyard Fiction"
    tracks = [
        {"track": "Lanterns in the Rain", "artist": artist, "album": "Evening Sketches",
         "edition": "", "link": "", "note": "Fictional track for a walk after class."},
        {"track": "The Last Library Light", "artist": artist, "album": "Evening Sketches",
         "edition": "", "link": "", "note": "A fictional album closer."},
    ]
    for profile, track in zip((first.profile, second.profile), tracks):
        old = profile.music_taste_json or {}
        profile.music_taste_json = {**old, "artists": [*old.get("artists", []), artist],
            "songs": [{"title": item["track"], "artist": artist} for item in tracks],
            "albums": [{"title": "Evening Sketches", "artist": artist}],
            "current": {"title": track["track"], "artist": artist},
            "concerts": ["An acoustic set in the courtyard"],
            "prompts": [{"key": "late-night", "answer": track["track"] + " for a quiet walk back."}]}

    playlist = SharedPlaylist(id=uuid4().hex, match_id=current_match.id, owner_id=first.id, client_id=uuid4().hex,
        digest=signature({"title": "The walk home"}), title="The walk home",
        description="Two fictional picks for the end of the day.", updated_at=now)
    db.add(playlist)
    db.flush()
    for position, (owner, content) in enumerate(zip((first, second), tracks)):
        db.add(PlaylistTrack(id=uuid4().hex, playlist_id=playlist.id, author_id=owner.id, client_id=uuid4().hex,
                             track_key=track_key(content), position=position, content=content))

    def game_example(match, kind, rounds, *, pending=False):
        game = Game(id=uuid4().hex, client_id=uuid4().hex, match_id=match.id,
            live_key=f"{match.id}:{kind}", inviter_id=match.user1_id, invitee_id=match.user2_id,
            kind=kind, status="pending" if pending else "active", round_count=rounds, round_no=1,
            phase="answer", version=1, created_at=now, expires_at=now + timedelta(days=3 if pending else 10),
            content=snapshot(kind, rounds, False, set()))
        db.add(game)
        db.flush()
        return game

    aux = game_example(current_match, "aux", 3)
    rows = {}
    for number in range(1, 4):
        aux.round_no = number
        for owner, song in zip((first, second), tracks):
            record(db, aux, rows, owner.id, {"track": None if number == 3 else song})
    close_game(aux, "completed", now)
    game_example(archived_match, "aux", 3, pending=True)

    roulette = game_example(archived_match, "roulette", 1)
    rows = {}
    for uid in (roulette.inviter_id, roulette.invitee_id):
        record(db, roulette, rows, uid, {"choices": {"budget": {"options": ["Free"], "strict": True}}})
    roulette.plan = suggest_date(roulette, rows)
    roulette.version = roulette.plan["revision"]
    roulette.phase = "plan"

    idea = IDEAS["photo-walk"]
    bucket = DateBucketItem(id=uuid4().hex, match_id=current_match.id, owner_id=first.id, client_id=uuid4().hex,
        idea_key=signature(music_key(idea["title"])), digest=signature(idea), idea=idea, created_at=now)
    db.add(bucket)
    db.flush()
    db.add(DateBucketChoice(item_id=bucket.id, user_id=second.id, interested=True, saved=True))
    proposal = game_example(current_match, "roulette", 1)
    proposal.phase = "plan"
    proposal.plan = {"idea": idea, "bucket_id": bucket.id, "window": "Weekend", "categories": [],
                     "revision": 1, "proposed": True, "confirmations": [], "saved": False}
    bucket.game_seq = proposal.seq

    agreed = game_example(current_match, "date", 1)
    agreed.phase = "plan"
    agreed.plan = {"categories": [{"id": "activity", "label": "Activity", "suggested": "Coffee", "alternatives": []}],
                   "revision": 1, "confirmations": [first.id, second.id], "saved": True}
    close_game(agreed, "completed", now)
    db.add(DateReflection(game_seq=agreed.seq, user_id=first.id, revision=1, occurred=True, enjoyed=True,
                          again=None, share_interest=False, note="Fictional note: I enjoyed the sketchbooks.",
                          updated_at=now))
