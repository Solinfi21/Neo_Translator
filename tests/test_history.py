"""Unit tests for the local OCR Photo History store."""

from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.history import OcrHistoryStore


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        store = OcrHistoryStore(
            json_path=tmp_path / "history.json",
            thumbs_dir=tmp_path / "thumbs",
            max_items=2,
        )

        # Create dummy JPEG bytes via Pillow
        from PIL import Image

        img = Image.new("RGB", (640, 480), color=(30, 80, 160))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        jpg = buf.getvalue()

        e1 = store.add_entry(
            image_bytes=jpg,
            src_lang="en",
            tgt_lang="hi",
            source_text="EXIT",
            translated_text="बाहर निकलें",
            orig_width=3264,
            orig_height=2448,
            orig_mp=7.99,
            backend="tesseract",
        )
        assert e1["has_thumb"] is True
        assert store.get_thumbnail_path(str(e1["id"])) is not None

        e2 = store.add_entry(
            image_bytes=jpg,
            src_lang="hi",
            tgt_lang="en",
            source_text="स्वागत है",
            translated_text="Welcome",
            orig_width=2560,
            orig_height=1920,
            orig_mp=4.92,
            backend="tesseract",
        )
        e3 = store.add_entry(
            image_bytes=jpg,
            src_lang="en",
            tgt_lang="hi",
            source_text="MENU",
            translated_text="मेन्यू",
            orig_width=3264,
            orig_height=2448,
            orig_mp=7.99,
            backend="tesseract",
        )

        # Max items = 2 -> oldest (e1) should be pruned along with its thumbnail
        items = store.list_entries()
        assert len(items) == 2 and items[0]["id"] == e3["id"] and items[1]["id"] == e2["id"]
        assert store.get_thumbnail_path(str(e1["id"])) is None

        assert store.delete_entry(str(e2["id"])) is True
        assert len(store.list_entries()) == 1
        assert store.clear_all() == 1
        assert len(store.list_entries()) == 0

    print("ALL OCR HISTORY UNIT TESTS PASSED!")


if __name__ == "__main__":
    main()
