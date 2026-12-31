"""Offline Speech-to-Text (ASR) using faster-whisper INT8."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from app.config import CPU_THREADS, LANGUAGES, MODELS_DIR, SAMPLE_RATE, WHISPER_MODEL_SIZE


class OfflineASR:
    """Keeps quantized Whisper model resident in RAM for fast multi-language transcription."""

    def __init__(
        self,
        model_size: str = WHISPER_MODEL_SIZE,
        model_dir: Path | None = None,
        cpu_threads: int = CPU_THREADS,
    ) -> None:
        resolved_dir = model_dir or (MODELS_DIR / "whisper" / model_size)
        if not resolved_dir.exists():
            raise FileNotFoundError(
                f"Whisper model directory not found at {resolved_dir}. "
                f"Run `python scripts/setup_models.py --whisper-size {model_size}` first."
            )
        self.model_dir = resolved_dir
        self.model_size = model_size
        self.model = WhisperModel(
            str(resolved_dir),
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads,
            num_workers=1,
            local_files_only=True,
        )

    def detect_between(self, audio: np.ndarray, lang_a: str, lang_b: str) -> tuple[str, str, float]:
        """Detect whether spoken audio is lang_a or lang_b and return (src, tgt, detect_ms)."""
        code_a = LANGUAGES[lang_a]["whisper_code"]
        code_b = LANGUAGES[lang_b]["whisper_code"]
        if not code_a and not code_b:
            raise ValueError("Neither selected language supports speech recognition.")
        if not code_a:
            return lang_b, lang_a, 0.0
        if not code_b:
            return lang_a, lang_b, 0.0

        t0 = time.perf_counter()
        _top_lang, _top_prob, all_probs = self.model.detect_language(audio=audio)
        prob_map = {code: prob for code, prob in all_probs}

        score_a = prob_map.get(code_a, 0.0)
        score_b = prob_map.get(code_b, 0.0)

        # Merge Whisper's Hindi/Urdu phonetic split when only Hindi is in the pair
        if "ur" not in (code_a, code_b):
            if code_a == "hi":
                score_a += prob_map.get("ur", 0.0)
            elif code_b == "hi":
                score_b += prob_map.get("ur", 0.0)

        detect_ms = (time.perf_counter() - t0) * 1000.0
        if score_a >= score_b:
            return lang_a, lang_b, detect_ms
        return lang_b, lang_a, detect_ms

    def transcribe(self, audio: np.ndarray, src_lang: str) -> tuple[str, float]:
        """Transcribe 16kHz mono float32 audio into text using explicit source language."""
        if audio.size < int(SAMPLE_RATE * 0.2):
            return "", 0.0
        lang_code = LANGUAGES[src_lang]["whisper_code"]
        if not lang_code:
            raise ValueError(
                f"{LANGUAGES[src_lang]['hindi_name']} के लिए बोलकर इनपुट (ASR) उपलब्ध नहीं है — कृपया नीचे टेक्स्ट से अनुवाद करें।"
            )
        t0 = time.perf_counter()
        segments, _info = self.model.transcribe(
            audio,
            language=lang_code,
            beam_size=1,
            best_of=1,
            temperature=0.0,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 300},
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return text, elapsed_ms
