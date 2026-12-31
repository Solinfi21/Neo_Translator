"""End-to-end offline Speech-to-Speech and Text-to-Speech pipeline orchestrator."""

from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass

import numpy as np
import psutil

from app.asr import OfflineASR
from app.config import LANGUAGES, VOICE_PROFILE_IDS, default_target_lang
from app.language_manager import LanguagePackManager
from app.ocr import OcrResult, OfflineOCR
from app.phrasebook import TourismPhrasebook
from app.translator import OfflineTranslator
from app.tts import OfflineTTS


@dataclass
class TranslationResult:
    src_lang: str
    tgt_lang: str
    source_text: str
    translated_text: str
    audio_wav_b64: str
    route: str
    asr_ms: float
    nmt_ms: float
    tts_ms: float
    total_ms: float
    ram_mb: float

    def to_dict(self) -> dict[str, object]:
        return {
            "src_lang": self.src_lang,
            "tgt_lang": self.tgt_lang,
            "source_text": self.source_text,
            "translated_text": self.translated_text,
            "audio_wav_b64": self.audio_wav_b64,
            "route": self.route,
            "asr_ms": round(self.asr_ms, 1),
            "nmt_ms": round(self.nmt_ms, 1),
            "tts_ms": round(self.tts_ms, 1),
            "total_ms": round(self.total_ms, 1),
            "ram_mb": round(self.ram_mb, 1),
        }


def get_process_ram_mb() -> float:
    return psutil.Process(os.getpid()).memory_info().rss / (1024.0 * 1024.0)


class TranslatorEngine:
    """Keeps ASR, NMT, TTS, and Tourism Phrasebook resident in RAM for sub-2.5s turns."""

    def __init__(self) -> None:
        self.pack_manager = LanguagePackManager()
        self.phrasebook = TourismPhrasebook()
        self.asr = OfflineASR()
        self.translator = OfflineTranslator()
        self.tts = OfflineTTS()
        self.ocr = OfflineOCR()
        self.voice_speed: float = 1.0
        self.voice_profiles: dict[str, str] = {}
        self._phrase_cache: dict[str, list[dict[str, str]]] = {}

    def set_voice_speed(self, speed: float) -> float:
        """Update default TTS speech speed multiplier (0.25x to 2.0x)."""
        self.voice_speed = self.tts.clamp_speed(speed)
        return self.voice_speed

    def set_voice_profile(self, lang: str, profile_id: str) -> str:
        """Set active voice profile ('female_1', 'female_2', 'male_1', 'male_2') for a language."""
        if lang not in LANGUAGES:
            raise ValueError(f"Unsupported language: {lang}")
        if profile_id not in VOICE_PROFILE_IDS:
            raise ValueError(f"Unsupported voice profile: {profile_id}")
        self.voice_profiles[lang] = profile_id
        return profile_id

    def speak_text(
        self,
        text: str,
        lang: str,
        speed: float | None = None,
        voice_profile: str | None = None,
    ) -> tuple[bytes, float]:
        """Directly synthesize text in lang using configured speed & voice profile."""
        if lang not in LANGUAGES:
            raise ValueError(f"Unsupported language: {lang}")
        if not self.pack_manager.is_installed(lang):
            raise FileNotFoundError(
                f"{LANGUAGES[lang]['hindi_name']} इंस्टॉल नहीं है — Settings → Add से इंस्टॉल करें।"
            )
        active_speed = self.voice_speed if speed is None else speed
        active_voice = voice_profile or self.voice_profiles.get(lang, "female_1")
        return self.tts.synthesize_wav_bytes(text, lang, speed=active_speed, voice_profile=active_voice)

    def get_phrases_for_lang(self, lang: str) -> list[dict[str, str]]:
        """Return phrasebook items containing text in the requested language."""
        if lang not in LANGUAGES:
            raise ValueError(f"Unsupported language: {lang}")
        entries = self.phrasebook.list_by_category()
        if all(item.get(lang) for item in entries):
            return [{"id": item["id"], "category": item["category"], "text": item[lang]} for item in entries]
        if lang in self._phrase_cache:
            return self._phrase_cache[lang]
        en_texts = [item["en"] for item in entries]
        translated = self.translator.translate_many(en_texts, "en", lang)
        result = [
            {
                "id": item["id"],
                "category": item["category"],
                "text": tr or item["en"],
            }
            for item, tr in zip(entries, translated)
        ]
        self._phrase_cache[lang] = result
        return result

    def _finish_translation(
        self,
        clean_text: str,
        src_lang: str,
        tgt_lang: str,
        asr_ms: float,
        t_start: float,
        speed: float | None = None,
        voice_profile: str | None = None,
    ) -> tuple[TranslationResult, bytes]:
        phrase_hit = self.phrasebook.lookup(clean_text, src_lang, tgt_lang)
        if phrase_hit is not None:
            translated_text = phrase_hit
            nmt_ms = 0.0
            route = "Phrasebook (0ms)"
        else:
            translated_text, nmt_ms = self.translator.translate(clean_text, src_lang, tgt_lang)
            route = "NLLB-200 INT8"

        active_speed = self.voice_speed if speed is None else speed
        active_voice = voice_profile or self.voice_profiles.get(tgt_lang, "female_1")
        wav_bytes, tts_ms = self.tts.synthesize_wav_bytes(
            translated_text,
            tgt_lang,
            speed=active_speed,
            voice_profile=active_voice,
        )
        total_ms = (time.perf_counter() - t_start) * 1000.0

        result = TranslationResult(
            src_lang=src_lang,
            tgt_lang=tgt_lang,
            source_text=clean_text,
            translated_text=translated_text,
            audio_wav_b64=base64.b64encode(wav_bytes).decode("ascii"),
            route=route,
            asr_ms=asr_ms,
            nmt_ms=nmt_ms,
            tts_ms=tts_ms,
            total_ms=total_ms,
            ram_mb=get_process_ram_mb(),
        )
        return result, wav_bytes

    def _resolve_pair(self, src_lang: str, tgt_lang: str | None) -> tuple[str, str]:
        if src_lang not in LANGUAGES:
            raise ValueError(f"Unsupported source language: {src_lang}")
        target = tgt_lang or default_target_lang(src_lang)
        if target not in LANGUAGES:
            raise ValueError(f"Unsupported target language: {target}")
        if not self.pack_manager.is_installed(src_lang):
            raise FileNotFoundError(
                f"{LANGUAGES[src_lang]['hindi_name']} इंस्टॉल नहीं है — Settings → Add से इंस्टॉल करें।"
            )
        if not self.pack_manager.is_installed(target):
            raise FileNotFoundError(
                f"{LANGUAGES[target]['hindi_name']} इंस्टॉल नहीं है — Settings → Add से इंस्टॉल करें।"
            )
        return src_lang, target

    def translate_text(
        self,
        text: str,
        src_lang: str,
        tgt_lang: str | None = None,
        speed: float | None = None,
        voice_profile: str | None = None,
    ) -> tuple[TranslationResult, bytes]:
        src_lang, resolved_tgt = self._resolve_pair(src_lang, tgt_lang)
        t_start = time.perf_counter()
        clean_text = text.strip()
        if not clean_text:
            empty = TranslationResult(
                src_lang=src_lang,
                tgt_lang=resolved_tgt,
                source_text="",
                translated_text="",
                audio_wav_b64="",
                route="empty",
                asr_ms=0.0,
                nmt_ms=0.0,
                tts_ms=0.0,
                total_ms=0.0,
                ram_mb=get_process_ram_mb(),
            )
            return empty, b""
        return self._finish_translation(
            clean_text, src_lang, resolved_tgt, 0.0, t_start, speed=speed, voice_profile=voice_profile
        )

    def translate_audio(
        self,
        audio: np.ndarray,
        src_lang: str,
        tgt_lang: str | None = None,
        speed: float | None = None,
        voice_profile: str | None = None,
    ) -> tuple[TranslationResult, bytes]:
        src_lang, resolved_tgt = self._resolve_pair(src_lang, tgt_lang)
        t_start = time.perf_counter()

        source_text, asr_ms = self.asr.transcribe(audio, src_lang)
        if not source_text:
            empty = TranslationResult(
                src_lang=src_lang,
                tgt_lang=resolved_tgt,
                source_text="",
                translated_text="",
                audio_wav_b64="",
                route="no-speech",
                asr_ms=asr_ms,
                nmt_ms=0.0,
                tts_ms=0.0,
                total_ms=(time.perf_counter() - t_start) * 1000.0,
                ram_mb=get_process_ram_mb(),
            )
            return empty, b""
        return self._finish_translation(
            source_text, src_lang, resolved_tgt, asr_ms, t_start, speed=speed, voice_profile=voice_profile
        )

    def translate_auto_audio(
        self,
        audio: np.ndarray,
        lang_a: str,
        lang_b: str,
        speed: float | None = None,
        voice_profiles: dict[str, str] | None = None,
    ) -> tuple[TranslationResult, bytes]:
        """Auto-detect which of (lang_a, lang_b) was spoken and translate to the other."""
        self._resolve_pair(lang_a, lang_b)
        t_start = time.perf_counter()

        src_lang, tgt_lang, detect_ms = self.asr.detect_between(audio, lang_a, lang_b)
        source_text, transcribe_ms = self.asr.transcribe(audio, src_lang)
        asr_ms = detect_ms + transcribe_ms
        if not source_text:
            empty = TranslationResult(
                src_lang=src_lang,
                tgt_lang=tgt_lang,
                source_text="",
                translated_text="",
                audio_wav_b64="",
                route="no-speech",
                asr_ms=asr_ms,
                nmt_ms=0.0,
                tts_ms=0.0,
                total_ms=(time.perf_counter() - t_start) * 1000.0,
                ram_mb=get_process_ram_mb(),
            )
            return empty, b""
        prof = (voice_profiles or {}).get(tgt_lang)
        return self._finish_translation(
            source_text, src_lang, tgt_lang, asr_ms, t_start, speed=speed, voice_profile=prof
        )

    def translate_image(
        self,
        image_bytes: bytes,
        src_lang: str,
        tgt_lang: str | None = None,
        speed: float | None = None,
        voice_profile: str | None = None,
        camera_profile: str = "8mp",
    ) -> tuple[TranslationResult, OcrResult, bytes]:
        """Run offline 5-8 MP Camera OCR, then translate via Phrasebook/NLLB and synthesize TTS."""
        src_lang, resolved_tgt = self._resolve_pair(src_lang, tgt_lang)
        t_start = time.perf_counter()

        ocr_res = self.ocr.extract_text(image_bytes, src_lang, camera_profile=camera_profile)
        if not ocr_res.text:
            empty = TranslationResult(
                src_lang=src_lang,
                tgt_lang=resolved_tgt,
                source_text="",
                translated_text="",
                audio_wav_b64="",
                route="no-text",
                asr_ms=ocr_res.ocr_ms,
                nmt_ms=0.0,
                tts_ms=0.0,
                total_ms=(time.perf_counter() - t_start) * 1000.0,
                ram_mb=get_process_ram_mb(),
            )
            return empty, ocr_res, b""

        res, wav_bytes = self._finish_translation(
            ocr_res.text,
            src_lang,
            resolved_tgt,
            ocr_res.ocr_ms,
            t_start,
            speed=speed,
            voice_profile=voice_profile,
        )
        res.route = f"OCR ({ocr_res.backend}) → {res.route}"
        return res, ocr_res, wav_bytes
