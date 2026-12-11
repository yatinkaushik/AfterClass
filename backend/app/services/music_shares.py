"""Keep chat music cards as scoped references with a neutral unavailable state."""
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.models import User
from app.services.features import availability, require
from app.models.experiences import MusicShare, SharedPlaylist
from app.models.games import Game
from app.schemas.music import MusicShareDraft
from app.services.chat import aware, send_digest, visible_message
from app.services.experience_games import aux_revealed
from app.services.experiences import deadline, playlist_row, signature, unavailable
from app.services.game_play import answer_at, counterpart
from app.services.games import game_hidden, game_rows, get_game
from app.services.music_content import track_content


def share_signature(draft: MusicShareDraft) -> str:
    return send_digest(signature(draft.model_dump(mode="json")), "music-share", None)


def exchange_deadline(game):
    if game.status == "completed" and game.closed_at:
        return aware(game.closed_at) + timedelta(days=settings.GAME_HISTORY_DAYS)
    return aware(game.expires_at)


def aux_track(db, context, viewer, game_id, number, side, now) -> dict:
    require(availability(db, db.get(User, viewer).campus_id), "pass_the_aux")
    game = get_game(db, context, game_id, viewer)
    if exchange_deadline(game) <= now or not aux_revealed(game, number):
        raise unavailable()
    owner = viewer if side == "you" else counterpart(game, viewer)
    track = (answer_at(game_rows(db, game), number, owner) or {}).get("track")
    if not track:
        raise unavailable()
    return track


def chat_track(db, context, viewer, message_id, now) -> dict:
    item = visible_message(db, context.match_id, message_id, viewer)
    if item.withdrawn_at:
        raise unavailable()
    share = db.scalar(select(MusicShare).where(MusicShare.message_id == message_id, MusicShare.kind == "track",
                                              MusicShare.expires_at > now))
    if not share or not share.content:
        raise unavailable()
    return share.content


def share_record(db, draft, viewer, now, *, context=None) -> MusicShare:
    flags = availability(db, db.get(User, viewer).campus_id)
    require(flags, "music_chemistry")
    if draft.playlist_id:
        require(flags, "playlists")
    if draft.aux_id:
        require(flags, "pass_the_aux")
    if sum(item is not None for item in (draft.track, draft.playlist_id, draft.aux_id)) != 1:
        raise HTTPException(422, "Choose exactly one track, playlist or music exchange to share.")
    row = MusicShare(digest=share_signature(draft), expires_at=now + timedelta(days=settings.EXPERIENCE_RETENTION_DAYS))
    if draft.track:
        row.kind, row.content = "track", track_content(draft.track)
    elif not context:
        raise unavailable()
    elif draft.playlist_id:
        row.kind = "playlist"
        row.playlist_id = playlist_row(db, context, draft.playlist_id, now).id
    else:
        game = get_game(db, context, draft.aux_id, viewer)
        if exchange_deadline(game) <= now or not aux_revealed(game, 1):
            raise unavailable()
        row.kind, row.game_seq = "aux", game.seq
    return row


def share_outputs(db, message_ids, viewer, now, *, match_id=None, campus=False) -> dict:
    if not message_ids:
        return {}
    key = MusicShare.campus_message_id if campus else MusicShare.message_id
    rows = db.scalars(select(MusicShare).where(key.in_(message_ids))).all()
    if not rows:
        return {}
    flags = availability(db, db.get(User, viewer).campus_id)
    playlists = {}
    games = {}
    if match_id and not campus:
        playlists = {item.id: item for item in db.scalars(select(SharedPlaylist).where(
            SharedPlaylist.id.in_([row.playlist_id for row in rows if row.playlist_id]),
            SharedPlaylist.match_id == match_id, SharedPlaylist.status != "closed", SharedPlaylist.updated_at > deadline(now),
        ))}
        games = {item.seq: item for item in db.scalars(select(Game).where(
            Game.seq.in_([row.game_seq for row in rows if row.game_seq]),
            Game.match_id == match_id, Game.kind == "aux", ~game_hidden(viewer),
        )) if exchange_deadline(item) > now and aux_revealed(item, 1)}
    result = {}
    for row in rows:
        item = {"kind": "unavailable"}
        expiry = aware(row.expires_at)
        if flags["music_chemistry"] and expiry > now:
            if row.kind == "track" and row.content:
                item = {"kind": "track", "track": row.content}
            elif flags["playlists"] and row.playlist_id in playlists:
                playlist = playlists[row.playlist_id]
                item = {"kind": "playlist", "id": playlist.id, "title": playlist.title}
                expiry = min(expiry, aware(playlist.updated_at) + timedelta(days=settings.EXPERIENCE_RETENTION_DAYS))
            elif flags["pass_the_aux"] and row.game_seq in games:
                game = games[row.game_seq]
                item = {"kind": "aux", "id": game.id}
                expiry = min(expiry, exchange_deadline(game))
        if item["kind"] != "unavailable":
            item["expires_at"] = expiry
        result[row.campus_message_id if campus else row.message_id] = item
    return result
