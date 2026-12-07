"""Accept track metadata and direct outbound links without contacting providers."""
import re
from hashlib import sha256
import json
from urllib.parse import parse_qs, unquote, urlsplit

from fastapi import HTTPException

from app.schemas.music import MusicMetadata, TrackDraft, music_key
from app.services.double_dates import clean_text

YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
SLUG = r"[A-Za-z0-9][A-Za-z0-9_-]{0,160}"
SOUNDCLOUD_RESERVED = {"discover", "settings", "connect", "redirect", "oauth", "oauth2", "search", "upload", "you", "pages"}


def music_link(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    try:
        parsed = urlsplit(value)
        host = parsed.netloc
        path = parsed.path
        if parsed.scheme != "https" or parsed.fragment or re.search(r"[\x00-\x20\\\x7f]", value):
            raise ValueError
        if host == "open.spotify.com" and re.fullmatch(r"/(?:track|album)/[A-Za-z0-9]{22}", path):
            return f"https://{host}{path}"
        if host == "music.apple.com" and re.fullmatch(r"/[a-z]{2}/album/(?:[A-Za-z0-9_%.-]+/)?[0-9]{1,20}", path):
            if any(piece in {".", ".."} or re.search(r"[/\\?#%\x00-\x1f]", piece)
                   for piece in map(unquote, path.split("/"))):
                raise ValueError
            tracks = parse_qs(parsed.query, max_num_fields=16).get("i", [])
            suffix = f"?i={tracks[0]}" if len(tracks) == 1 and re.fullmatch(r"[0-9]{1,20}", tracks[0]) else ""
            return f"https://{host}{path}{suffix}"
        if host in {"music.youtube.com", "www.youtube.com", "youtube.com"} and path == "/watch":
            videos = parse_qs(parsed.query, max_num_fields=16).get("v", [])
            if len(videos) == 1 and YOUTUBE_ID.fullmatch(videos[0]):
                return f"https://{'music.youtube.com' if host == 'music.youtube.com' else 'www.youtube.com'}/watch?v={videos[0]}"
        if host == "youtu.be" and YOUTUBE_ID.fullmatch(path.removeprefix("/")) and path.startswith("/"):
            return f"https://www.youtube.com/watch?v={path[1:]}"
        if host == "soundcloud.com" and re.fullmatch(f"/{SLUG}/{SLUG}", path) and path.split("/")[1].lower() not in SOUNDCLOUD_RESERVED:
            return f"https://{host}{path}"
        if re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,50}[a-z0-9])?\.bandcamp\.com", host) and re.fullmatch(
            f"/(?:track|album)/{SLUG}", path,
        ):
            return f"https://{host}{path}"
        if host in {"www.jiosaavn.com", "jiosaavn.com"} and re.fullmatch(f"/(?:song|album)/{SLUG}/{SLUG}", path):
            return f"https://www.jiosaavn.com{path}"
    except (ValueError, UnicodeError):
        pass
    raise HTTPException(422, "Use a direct HTTPS track or album link from a supported music provider.")


def track_content(draft: MusicMetadata | TrackDraft) -> dict:
    content = {key: clean_text(value, public_plan=True) for key, value in draft.model_dump(exclude={"link"}).items()}
    content["link"] = music_link(draft.link)
    return content


def track_key(content: dict) -> str:
    value = json.dumps([music_key(content.get(key, "")) for key in ("track", "artist", "edition")], ensure_ascii=False)
    return sha256(value.encode()).hexdigest()
