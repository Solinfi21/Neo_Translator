"""Local offline OCR photo history store with compact JPEG thumbnails."""

from __future__ import annotations

import io
import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.config import DATA_DIR

HISTORY_JSON_PATH: Path = DATA_DIR / "ocr_history.json"
HISTORY_THUMBS_DIR: Path = DATA_DIR / "ocr_history_thumbs"
MAX_HISTORY_ITEMS = 50

try:
    from PIL import Image, ImageOps

    _HAS_PIL = True
except ImportError:
    Image = None  # type: ignore[assignment]
    ImageOps = None  # type: ignore[assignment]
    _HAS_PIL = False


class OcrHistoryStore:
    """Thread-safe local history manager for scanned Camera OCR images and translations."""

    def __init__(
        self,
        json_path: Path = HISTORY_JSON_PATH,
        thumbs_dir: Path = HISTORY_THUMBS_DIR,
        max_items: int = MAX_HISTORY_ITEMS,
    ) -> None:
        self.json_path = json_path
        self.thumbs_dir = thumbs_dir
        self.max_items = max_items
        self._lock = threading.Lock()
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)

    def _load(self) -> list[dict[str, object]]:
        if not self.json_path.exists():
            return []
        try:
            raw = json.loads(self.json_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return [item for item in raw if isinstance(item, dict)]
        except Exception:
            pass
        return []

    def _save(self, items: list[dict[str, object]]) -> None:
        self.json_path.parent.mkdir(parents=True, exist_ok=True)
        self.json_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    def _make_thumbnail(self, image_bytes: bytes, entry_id: str) -> bool:
        if not _HAS_PIL or Image is None or ImageOps is None or not image_bytes:
            return False
        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                rgb = ImageOps.exif_transpose(img).convert("RGB")
                rgb.thumbnail((240, 240), Image.Resampling.LANCZOS)
                out_path = self.thumbs_dir / f"{entry_id}.jpg"
                rgb.save(out_path, format="JPEG", quality=78, optimize=True)
            return True
        except Exception:
            return False

    def _remove_thumb(self, entry_id: str) -> None:
        thumb = self.thumbs_dir / f"{entry_id}.jpg"
        try:
            if thumb.exists():
                thumb.unlink()
        except Exception:
            pass

    def add_entry(
        self,
        *,
        image_bytes: bytes,
        src_lang: str,
        tgt_lang: str,
        source_text: str,
        translated_text: str,
        orig_width: int = 0,
        orig_height: int = 0,
        orig_mp: float = 0.0,
        backend: str = "",
    ) -> dict[str, object]:
        entry_id = uuid.uuid4().hex[:12]
        has_thumb = self._make_thumbnail(image_bytes, entry_id)
        entry: dict[str, object] = {
            "id": entry_id,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "src_lang": src_lang,
            "tgt_lang": tgt_lang,
            "source_text": source_text,
            "translated_text": translated_text,
            "orig_width": orig_width,
            "orig_height": orig_height,
            "orig_mp": round(orig_mp, 2),
            "backend": backend,
            "has_thumb": has_thumb,
        }
        with self._lock:
            items = self._load()
            items.insert(0, entry)
            if len(items) > self.max_items:
                dropped = items[self.max_items :]
                items = items[: self.max_items]
                for old in dropped:
                    old_id = str(old.get("id") or "")
                    if old_id:
                        self._remove_thumb(old_id)
            self._save(items)
        return entry

    def list_entries(self, limit: int = 50) -> list[dict[str, object]]:
        with self._lock:
            items = self._load()
        return items[: max(1, limit)]

    def get_thumbnail_path(self, entry_id: str) -> Optional[Path]:
        safe_id = "".join(ch for ch in entry_id if ch.isalnum())
        if not safe_id or safe_id != entry_id:
            return None
        path = self.thumbs_dir / f"{safe_id}.jpg"
        return path if path.exists() else None

    def delete_entry(self, entry_id: str) -> bool:
        with self._lock:
            items = self._load()
            remaining = [item for item in items if str(item.get("id")) != entry_id]
            if len(remaining) == len(items):
                return False
            self._save(remaining)
        self._remove_thumb(entry_id)
        return True

    def clear_all(self) -> int:
        with self._lock:
            items = self._load()
            count = len(items)
            self._save([])
        for item in items:
            old_id = str(item.get("id") or "")
            if old_id:
                self._remove_thumb(old_id)
        return count
