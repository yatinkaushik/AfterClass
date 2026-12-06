import io
import re
import struct
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, Request, status
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.core.config import settings

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_IMAGE_SIDE = 6000
MAX_IMAGE_PIXELS = 22_000_000
IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
IMAGE_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


async def read_upload(request: Request, maximum: int, *, content_types: set[str]) -> bytes:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in content_types:
        raise HTTPException(415, "Choose a supported media format.")
    length = request.headers.get("content-length", "")
    if length.isdecimal() and (len(length) > 20 or int(length) > maximum):
        raise HTTPException(413, "This upload is too large.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > maximum:
            raise HTTPException(413, "This upload is too large.")
        data.extend(chunk)
    return bytes(data)


def decode_photo(raw_bytes: bytes) -> Image.Image:
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image exceeds 8 MB limit",
        )
    try:
        with Image.open(io.BytesIO(raw_bytes), formats=list(IMAGE_FORMATS)) as source:
            width, height = source.size
            if max(width, height) > MAX_IMAGE_SIDE or width * height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions exceed the limit")
            if getattr(source, "is_animated", False):
                raise ValueError("Animated images are unsupported")
            source.verify()
        with Image.open(io.BytesIO(raw_bytes), formats=list(IMAGE_FORMATS)) as source:
            img = ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, OverflowError,
            IndexError, TypeError, struct.error):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Choose a valid still JPEG, PNG, or WebP image up to 6000 pixels per side and 22 megapixels.",
        )

    return img


def compact_webp(raw: bytes, *, large_image_error: str) -> bytes:
    image = decode_photo(raw)
    image.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
    image.info.clear()
    with io.BytesIO() as buffer:
        image.save(buffer, "WEBP", quality=84, method=4)
        data = buffer.getvalue()
    if len(data) > 750_000:
        raise HTTPException(413, large_image_error)
    return data


class MediaStorageService(ABC):
    """Abstract media storage interface (local filesystem now, S3/R2 later)."""

    @abstractmethod
    def save_profile_photo(self, user_id: int, raw_bytes: bytes, *, evidence: bool = False) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def delete_photo(self, photo_id: str, *, evidence: bool = False) -> None:
        raise NotImplementedError


class LocalImageService(MediaStorageService):
    """Processes images with Pillow, strips EXIF metadata, and stores locally."""

    def __init__(self, upload_dir: Path | None = None) -> None:
        self.upload_dir = upload_dir or settings.upload_path
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def save_profile_photo(self, user_id: int, raw_bytes: bytes, *, evidence: bool = False) -> dict[str, Any]:
        img = decode_photo(raw_bytes)

        photo_id = uuid4().hex
        full_name = f"{photo_id}.webp"
        thumb_name = f"{photo_id}_thumb.webp"

        # Resize/crop cleanly without EXIF metadata
        full_img = ImageOps.fit(img, (900, 1125), method=Image.Resampling.LANCZOS)
        thumb_img = ImageOps.fit(img, (320, 400), method=Image.Resampling.LANCZOS)

        directory = self.upload_dir / "verification" if evidence else self.upload_dir
        directory.mkdir(exist_ok=True)
        full_img.info.clear()
        thumb_img.info.clear()
        try:
            full_img.save(directory / full_name, format="WEBP", quality=86, method=4)
            if not evidence:
                thumb_img.save(directory / thumb_name, format="WEBP", quality=80, method=4)
        except OSError:
            self.delete_photo(photo_id, evidence=evidence)
            raise

        return {
            "id": photo_id,
            "url": f"/uploads/{full_name}",
            "thumb_url": f"/uploads/{thumb_name}",
        }

    def delete_photo(self, photo_id: str, *, evidence: bool = False) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", photo_id):
            return
        directories = (self.upload_dir / "verification", self.upload_dir) if evidence else (self.upload_dir,)
        for directory in directories:
            for suffix in (".webp", "_thumb.webp", ".png"):
                (directory / f"{photo_id}{suffix}").unlink(missing_ok=True)

    def generate_demo_avatar(
        self,
        slug: str,
        initials: str,
        bg_hex: str,
        accent_hex: str,
        skin_hex: str = "#E0A98B",
        hair_hex: str = "#231B2E",
        shirt_hex: str = "#F45B87",
        hair_style: str = "wavy",
        glasses: bool = False,
    ) -> dict[str, Any]:
        """Generate an original, offline-ready illustrated portrait PNG for fictional demo profiles."""
        filename = f"demo_{slug}_v2.png"
        filepath = self.upload_dir / filename
        if not filepath.exists():
            w, h = 640, 800
            def _rgb(hx: str) -> tuple[int, int, int]:
                c = hx.lstrip("#")
                return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))

            bg_rgb = _rgb(bg_hex)
            ac_rgb = _rgb(accent_hex)
            skin_rgb = _rgb(skin_hex)
            hair_rgb = _rgb(hair_hex)
            shirt_rgb = _rgb(shirt_hex)

            img = Image.new("RGB", (w, h), bg_rgb)
            draw = ImageDraw.Draw(img)

            # Warm studio gradient background
            for y in range(h):
                t = y / h
                r = int(bg_rgb[0] * (1 - t * 0.5) + ac_rgb[0] * (t * 0.5))
                g = int(bg_rgb[1] * (1 - t * 0.5) + ac_rgb[1] * (t * 0.5))
                b = int(bg_rgb[2] * (1 - t * 0.5) + ac_rgb[2] * (t * 0.5))
                draw.line([(0, y), (w, y)], fill=(r, g, b))

            # Soft ambient bokeh circles
            draw.ellipse([w - 260, -80, w + 100, 280], fill=ac_rgb)
            draw.ellipse([-120, h - 260, 220, h + 80], fill=ac_rgb)

            cx = w // 2
            # Back hair for long/wavy styles
            if hair_style in ("long", "wavy"):
                draw.ellipse([cx - 150, 145, cx + 150, 490], fill=hair_rgb)

            # Shoulders & outfit
            draw.ellipse([cx - 210, 500, cx + 210, 900], fill=shirt_rgb)
            # Neck
            draw.rectangle([cx - 38, 430, cx + 38, 540], fill=skin_rgb)

            # Face
            draw.ellipse([cx - 110, 195, cx + 110, 455], fill=skin_rgb)

            # Ears
            draw.ellipse([cx - 122, 305, cx - 94, 355], fill=skin_rgb)
            draw.ellipse([cx + 94, 305, cx + 122, 355], fill=skin_rgb)

            # Hair crown / fringe
            if hair_style == "curly":
                for ox, oy, rad in [(-75, 195, 58), (0, 175, 68), (75, 195, 58), (-95, 245, 45), (95, 245, 45)]:
                    draw.ellipse([cx + ox - rad, oy - rad, cx + ox + rad, oy + rad], fill=hair_rgb)
            elif hair_style == "short":
                draw.chord([cx - 115, 170, cx + 115, 310], start=180, end=360, fill=hair_rgb)
                draw.ellipse([cx - 95, 175, cx + 95, 255], fill=hair_rgb)
            else:
                draw.chord([cx - 118, 170, cx + 118, 325], start=175, end=365, fill=hair_rgb)

            # Eyes
            eye_y = 315
            draw.ellipse([cx - 52, eye_y - 9, cx - 34, eye_y + 9], fill=(32, 24, 42))
            draw.ellipse([cx + 34, eye_y - 9, cx + 52, eye_y + 9], fill=(32, 24, 42))
            draw.ellipse([cx - 48, eye_y - 6, cx - 42, eye_y], fill=(255, 255, 255))
            draw.ellipse([cx + 38, eye_y - 6, cx + 44, eye_y], fill=(255, 255, 255))

            # Eyebrows
            draw.line([(cx - 60, eye_y - 24), (cx - 26, eye_y - 28)], fill=hair_rgb, width=6)
            draw.line([(cx + 26, eye_y - 28), (cx + 60, eye_y - 24)], fill=hair_rgb, width=6)

            # Optional glasses
            if glasses:
                draw.rounded_rectangle([cx - 72, eye_y - 22, cx - 16, eye_y + 22], radius=12, outline=(250, 246, 242), width=5)
                draw.rounded_rectangle([cx + 16, eye_y - 22, cx + 72, eye_y + 22], radius=12, outline=(250, 246, 242), width=5)
                draw.line([(cx - 16, eye_y), (cx + 16, eye_y)], fill=(250, 246, 242), width=5)

            # Warm smile
            draw.arc([cx - 36, 355, cx + 36, 405], start=15, end=165, fill=(130, 58, 66), width=5)

            img.save(filepath, format="PNG")

        return {
            "id": f"demo_{slug}_v2",
            "url": f"/uploads/{filename}",
            "thumb_url": f"/uploads/{filename}",
        }


media_service = LocalImageService()
