import io
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.core.config import settings

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB


class MediaStorageService(ABC):
    """Abstract media storage interface (local filesystem now, S3/R2 later)."""

    @abstractmethod
    def save_profile_photo(self, user_id: int, raw_bytes: bytes) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def delete_photo(self, photo_id: str) -> None:
        raise NotImplementedError


class LocalImageService(MediaStorageService):
    """Processes images with Pillow, strips EXIF metadata, and stores locally."""

    def __init__(self, upload_dir: Path | None = None) -> None:
        self.upload_dir = upload_dir or settings.upload_path
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def save_profile_photo(self, user_id: int, raw_bytes: bytes) -> dict[str, Any]:
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Image exceeds 8 MB limit",
            )
        try:
            img = Image.open(io.BytesIO(raw_bytes))
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or unsupported image file",
            )

        photo_id = f"u{user_id}_{uuid4().hex[:12]}"
        full_name = f"{photo_id}.webp"
        thumb_name = f"{photo_id}_thumb.webp"

        # Resize/crop cleanly without EXIF metadata
        full_img = ImageOps.fit(img, (900, 1125), method=Image.Resampling.LANCZOS)
        thumb_img = ImageOps.fit(img, (320, 400), method=Image.Resampling.LANCZOS)

        full_img.save(self.upload_dir / full_name, format="WEBP", quality=86, method=4)
        thumb_img.save(self.upload_dir / thumb_name, format="WEBP", quality=80, method=4)

        return {
            "id": photo_id,
            "url": f"/uploads/{full_name}",
            "thumb_url": f"/uploads/{thumb_name}",
        }

    def delete_photo(self, photo_id: str) -> None:
        for suffix in (".webp", "_thumb.webp", ".png"):
            p = self.upload_dir / f"{photo_id}{suffix}"
            if p.exists():
                p.unlink(missing_ok=True)

    def generate_demo_avatar(
        self, slug: str, initials: str, bg_hex: str, accent_hex: str
    ) -> dict[str, Any]:
        """Generate a clean, offline-ready gradient/monogram avatar PNG for demo profiles."""
        filename = f"demo_{slug}.png"
        filepath = self.upload_dir / filename
        if not filepath.exists():
            w, h = 640, 800
            bg_rgb = tuple(int(bg_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
            ac_rgb = tuple(int(accent_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))

            img = Image.new("RGB", (w, h), bg_rgb)
            draw = ImageDraw.Draw(img)
            # Subtle vertical gradient
            for y in range(h):
                t = y / h
                r = int(bg_rgb[0] * (1 - t * 0.45) + ac_rgb[0] * (t * 0.45))
                g = int(bg_rgb[1] * (1 - t * 0.45) + ac_rgb[1] * (t * 0.45))
                b = int(bg_rgb[2] * (1 - t * 0.45) + ac_rgb[2] * (t * 0.45))
                draw.line([(0, y), (w, y)], fill=(r, g, b))

            # Decorative circles
            draw.ellipse([w - 220, -60, w + 80, 240], fill=ac_rgb)
            draw.ellipse([-90, h - 240, 190, h + 40], fill=ac_rgb)

            # Center badge
            cx, cy, rad = w // 2, h // 2 - 20, 115
            draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(255, 255, 255))
            font = ImageFont.load_default(size=84)
            bbox = draw.textbbox((0, 0), initials, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text((cx - tw // 2, cy - th // 2 - 8), initials, fill=bg_rgb, font=font)

            img.save(filepath, format="PNG")

        return {
            "id": f"demo_{slug}",
            "url": f"/uploads/{filename}",
            "thumb_url": f"/uploads/{filename}",
        }


media_service = LocalImageService()
