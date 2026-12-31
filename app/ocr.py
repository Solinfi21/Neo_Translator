"""Offline Camera OCR engine tuned for 5 MP - 8 MP handheld hardware captures."""

from __future__ import annotations

import io
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.config import CAMERA_PROFILES, LANGUAGES, TESSERACT_LANG_CODES

try:
    from PIL import Image, ImageEnhance, ImageOps

    _HAS_PIL = True
except ImportError:
    Image = None  # type: ignore[assignment]
    ImageEnhance = None  # type: ignore[assignment]
    ImageOps = None  # type: ignore[assignment]
    _HAS_PIL = False

try:
    import pytesseract  # type: ignore[import-untyped]

    _HAS_PYTESSERACT = True
except ImportError:
    pytesseract = None  # type: ignore[assignment]
    _HAS_PYTESSERACT = False

try:
    from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-untyped]

    _HAS_RAPIDOCR = True
except ImportError:
    RapidOCR = None  # type: ignore[assignment]
    _HAS_RAPIDOCR = False

try:
    import easyocr  # type: ignore[import-untyped]

    _HAS_EASYOCR = True
except ImportError:
    easyocr = None  # type: ignore[assignment]
    _HAS_EASYOCR = False


@dataclass
class OcrResult:
    text: str
    backend: str
    ocr_ms: float
    orig_width: int
    orig_height: int
    orig_mp: float
    processed_width: int
    processed_height: int
    camera_profile: str
    target_resolution: str

    def to_dict(self) -> dict[str, object]:
        return {
            "text": self.text,
            "backend": self.backend,
            "ocr_ms": round(self.ocr_ms, 1),
            "orig_width": self.orig_width,
            "orig_height": self.orig_height,
            "orig_mp": round(self.orig_mp, 2),
            "processed_width": self.processed_width,
            "processed_height": self.processed_height,
            "camera_profile": self.camera_profile,
            "target_resolution": self.target_resolution,
        }


def resolve_camera_profile(profile_id: Optional[str]) -> tuple[str, dict[str, object]]:
    """Normalize requested camera profile to a valid 5MP/8MP spec."""
    key = (profile_id or "8mp").strip().lower()
    if key not in CAMERA_PROFILES:
        key = "8mp"
    return key, CAMERA_PROFILES[key]


class OfflineOCR:
    """100% offline OCR with 5-8 MP image preprocessing and pluggable local engines."""

    MAX_OCR_SIDE = 2048

    def __init__(self) -> None:
        self._rapid_engine = None
        self._easyocr_readers: dict[str, object] = {}
        self.tesseract_cmd = self._find_tesseract_binary()
        if self.tesseract_cmd and _HAS_PYTESSERACT and pytesseract is not None:
            pytesseract.pytesseract.tesseract_cmd = self.tesseract_cmd
        self.backend = self._detect_backend()

    @staticmethod
    def _find_tesseract_binary() -> Optional[str]:
        found = shutil.which("tesseract")
        if found:
            return found
        candidates = (
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
        )
        for path in candidates:
            if path and Path(path).exists():
                return path
        return None

    def _detect_backend(self) -> str:
        if _HAS_PYTESSERACT and self.tesseract_cmd:
            return "tesseract"
        if _HAS_RAPIDOCR:
            return "rapidocr"
        if _HAS_EASYOCR:
            return "easyocr"
        return "none"

    def available(self) -> bool:
        """True when both Pillow preprocessing and an offline OCR backend are ready."""
        return _HAS_PIL and self.backend != "none"

    def status(self) -> dict[str, object]:
        installed_backends: list[str] = []
        if _HAS_PYTESSERACT and self.tesseract_cmd:
            installed_backends.append("tesseract")
        if _HAS_RAPIDOCR:
            installed_backends.append("rapidocr")
        if _HAS_EASYOCR:
            installed_backends.append("easyocr")

        if not _HAS_PIL:
            message = "Pillow इंस्टॉल नहीं है (`pip install pillow`)।"
        elif not installed_backends:
            message = (
                "ऑफलाइन OCR इंजन उपलब्ध नहीं है। इंस्टॉल करें: "
                "`pip install pytesseract pillow` (और Tesseract OCR बाइनरी) या "
                "`pip install rapidocr-onnxruntime pillow`।"
            )
        else:
            message = f"ऑफलाइन OCR तैयार है ({self.backend})।"

        return {
            "available": self.available(),
            "pillow_installed": _HAS_PIL,
            "backend": self.backend,
            "installed_backends": installed_backends,
            "camera_profiles": CAMERA_PROFILES,
            "message": message,
        }

    def preprocess_image(
        self,
        image_bytes: bytes,
        camera_profile: Optional[str] = "8mp",
    ) -> tuple[object, dict[str, object]]:
        """Decode, EXIF-orient, resize safely for 5-8 MP hardware pipeline, and enhance contrast."""
        if not image_bytes:
            raise ValueError("इमेज डेटा खाली है।")
        if not _HAS_PIL or Image is None or ImageOps is None or ImageEnhance is None:
            raise RuntimeError("इमेज प्रोसेसिंग के लिए Pillow आवश्यक है: `pip install pillow`।")

        profile_key, profile = resolve_camera_profile(camera_profile)
        target_w = int(profile["width"])
        target_h = int(profile["height"])

        try:
            with Image.open(io.BytesIO(image_bytes)) as raw_img:
                oriented = ImageOps.exif_transpose(raw_img)
                rgb = oriented.convert("RGB")
        except Exception as exc:
            raise ValueError(f"अमान्य या खराब इमेज फ़ाइल: {exc}") from exc

        orig_w, orig_h = rgb.size
        orig_mp = (orig_w * orig_h) / 1_000_000.0

        # Cap working dimensions to keep CPU OCR responsive while preserving 5-8 MP crispness
        max_side = min(max(target_w, target_h), self.MAX_OCR_SIDE)
        work = rgb
        if max(orig_w, orig_h) > max_side:
            scale = max_side / float(max(orig_w, orig_h))
            new_size = (max(1, int(orig_w * scale)), max(1, int(orig_h * scale)))
            work = rgb.resize(new_size, Image.Resampling.LANCZOS)

        # Convert to grayscale, boost contrast & sharpness for signs/menus/documents
        gray = ImageOps.grayscale(work)
        gray = ImageOps.autocontrast(gray, cutoff=1)
        sharp = ImageEnhance.Sharpness(gray).enhance(1.6)

        proc_w, proc_h = sharp.size
        meta = {
            "orig_width": orig_w,
            "orig_height": orig_h,
            "orig_mp": orig_mp,
            "processed_width": proc_w,
            "processed_height": proc_h,
            "camera_profile": profile_key,
            "target_resolution": f"{target_w}x{target_h}",
        }
        return sharp, meta

    def _run_tesseract(self, img: object, src_lang: str) -> str:
        tess_lang = TESSERACT_LANG_CODES.get(src_lang, "eng")
        try:
            text = pytesseract.image_to_string(img, lang=tess_lang, config="--oem 3 --psm 6")
        except Exception:
            # Fallback to English if specific language traineddata isn't installed locally
            if tess_lang != "eng":
                text = pytesseract.image_to_string(img, lang="eng", config="--oem 3 --psm 6")
            else:
                raise
        return self._clean_text(text)

    def _run_rapidocr(self, img: object) -> str:
        import numpy as np

        if self._rapid_engine is None:
            self._rapid_engine = RapidOCR()
        arr = np.asarray(img)
        result, _elapse = self._rapid_engine(arr)
        if not result:
            return ""
        lines = [item[1].strip() for item in result if len(item) >= 2 and str(item[1]).strip()]
        return self._clean_text(" ".join(lines))

    def _run_easyocr(self, img: object, src_lang: str) -> str:
        import numpy as np

        lang_code = src_lang if src_lang in {"hi", "en", "es", "mr", "bn", "ta", "te", "kn", "ur"} else "en"
        reader = self._easyocr_readers.get(lang_code)
        if reader is None:
            langs = [lang_code] if lang_code == "en" else [lang_code, "en"]
            reader = easyocr.Reader(langs, gpu=False)
            self._easyocr_readers[lang_code] = reader
        arr = np.asarray(img)
        lines = reader.readtext(arr, detail=0, paragraph=True)  # type: ignore[attr-defined]
        return self._clean_text(" ".join(str(x) for x in lines))

    @staticmethod
    def _clean_text(raw: str) -> str:
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        return "\n".join(line for line in lines if line).strip()

    def extract_text(
        self,
        image_bytes: bytes,
        src_lang: str,
        camera_profile: Optional[str] = "8mp",
    ) -> OcrResult:
        """Extract text offline from a camera frame or uploaded image."""
        if src_lang not in LANGUAGES:
            raise ValueError(f"Unsupported language: {src_lang}")

        processed_img, meta = self.preprocess_image(image_bytes, camera_profile=camera_profile)
        if self.backend == "none":
            raise RuntimeError(str(self.status()["message"]))

        t0 = time.perf_counter()
        if self.backend == "tesseract":
            text = self._run_tesseract(processed_img, src_lang)
        elif self.backend == "rapidocr":
            text = self._run_rapidocr(processed_img)
        elif self.backend == "easyocr":
            text = self._run_easyocr(processed_img, src_lang)
        else:
            raise RuntimeError(f"Unsupported OCR backend: {self.backend}")
        ocr_ms = (time.perf_counter() - t0) * 1000.0

        return OcrResult(
            text=text,
            backend=self.backend,
            ocr_ms=ocr_ms,
            orig_width=int(meta["orig_width"]),
            orig_height=int(meta["orig_height"]),
            orig_mp=float(meta["orig_mp"]),
            processed_width=int(meta["processed_width"]),
            processed_height=int(meta["processed_height"]),
            camera_profile=str(meta["camera_profile"]),
            target_resolution=str(meta["target_resolution"]),
        )
