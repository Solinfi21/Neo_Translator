"""Unit tests for the offline 5-8 MP Camera OCR module and config."""

from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import CAMERA_PROFILES, LANGUAGES, TESSERACT_LANG_CODES
from app.ocr import OfflineOCR, resolve_camera_profile


def main() -> None:
    # 1. Verify 5 MP and 8 MP camera profiles & full language mapping
    assert "5mp" in CAMERA_PROFILES and "8mp" in CAMERA_PROFILES
    assert CAMERA_PROFILES["5mp"]["width"] == 2560 and CAMERA_PROFILES["5mp"]["height"] == 1920
    assert CAMERA_PROFILES["8mp"]["width"] == 3264 and CAMERA_PROFILES["8mp"]["height"] == 2448
    for code in LANGUAGES:
        assert code in TESSERACT_LANG_CODES, f"Missing Tesseract code for {code}"

    # 2. Verify profile fallback
    key, spec = resolve_camera_profile("unknown")
    assert key == "8mp" and spec["width"] == 3264

    # 3. Verify OfflineOCR status contract
    ocr = OfflineOCR()
    st = ocr.status()
    assert "available" in st and "backend" in st and "camera_profiles" in st and "message" in st
    print("[PASS] OCR status:", st["backend"], "available=", st["available"])

    # 4. Verify preprocessing pipeline if Pillow is installed
    if st["pillow_installed"]:
        from PIL import Image

        img = Image.new("RGB", (3264, 2448), color=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        processed, meta = ocr.preprocess_image(buf.getvalue(), camera_profile="8mp")
        assert processed is not None
        assert meta["orig_width"] == 3264 and meta["orig_height"] == 2448
        assert round(float(meta["orig_mp"]), 1) == 8.0
        assert max(int(meta["processed_width"]), int(meta["processed_height"])) <= ocr.MAX_OCR_SIDE
        print("[PASS] 8 MP image preprocessing verified:", meta)
    else:
        print("[SKIP] Pillow not installed in this environment; preprocessing test skipped.")

    print("ALL OCR UNIT TESTS PASSED!")


if __name__ == "__main__":
    main()
