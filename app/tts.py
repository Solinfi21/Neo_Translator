"""Offline Text-to-Speech (TTS) with per-language 2 Male / 2 Female voice profiles."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import threading
import time
import wave
from collections import OrderedDict
from pathlib import Path

from piper_tts import PiperVoice, SynthesisConfig

from app.config import LANGUAGES, PIPER_DIR, get_voice_profile


def _apply_pitch_shift(wav_bytes: bytes, semitones: float) -> bytes:
    """Shift pitch cleanly via ffmpeg while preserving speech tempo."""
    if abs(semitones) < 0.05 or not wav_bytes or shutil.which("ffmpeg") is None:
        return wav_bytes
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        sr = wf.getframerate()
    factor = 2.0 ** (semitones / 12.0)
    atempo = max(0.5, min(2.0, 1.0 / factor))
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "wav",
        "-i",
        "pipe:0",
        "-af",
        f"asetrate={sr}*{factor:.6f},aresample={sr},atempo={atempo:.6f}",
        "-f",
        "wav",
        "pipe:1",
    ]
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(cmd, input=wav_bytes, capture_output=True, check=False, creationflags=creationflags)
    if proc.returncode == 0 and len(proc.stdout) > 44:
        return proc.stdout
    return wav_bytes


class OfflineTTS:
    """Loads Piper voices lazily into RAM (capped LRU) and supports 4 voice profiles per language."""

    def __init__(self, models_dir: Path = PIPER_DIR, max_cached_voices: int = 6) -> None:
        self.models_dir = models_dir
        self.max_cached_voices = max_cached_voices
        self._lock = threading.Lock()
        self.voices: OrderedDict[str, tuple[PiperVoice, dict]] = OrderedDict()

        # Pre-warm default core voices if present
        for core_code in ("hi", "en"):
            vname = str(LANGUAGES[core_code]["piper_voice"])
            if self._voice_files_exist(vname):
                self._get_or_load_model(vname, core_code)

    def _voice_files_exist(self, voice_name: str | None) -> bool:
        if not voice_name:
            return False
        return (
            (self.models_dir / f"{voice_name}.onnx").exists()
            and (self.models_dir / f"{voice_name}.onnx.json").exists()
        )

    def _get_or_load_model(self, voice_name: str, lang: str) -> tuple[PiperVoice, dict]:
        if voice_name in self.voices:
            self.voices.move_to_end(voice_name)
            return self.voices[voice_name]

        onnx_path = self.models_dir / f"{voice_name}.onnx"
        cfg_path = self.models_dir / f"{voice_name}.onnx.json"
        if not onnx_path.exists() or not cfg_path.exists():
            raise FileNotFoundError(
                f"{LANGUAGES[lang]['hindi_name']} का ऑफलाइन वॉइस पैक इंस्टॉल नहीं है। "
                "Settings → Add से इसे इंस्टॉल करें।"
            )

        voice = PiperVoice.load(str(onnx_path), config_path=str(cfg_path))
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.voices[voice_name] = (voice, cfg)
        while len(self.voices) > self.max_cached_voices:
            self.voices.popitem(last=False)
        return voice, cfg

    def unload_voice(self, lang: str) -> None:
        """Drop all cached voice models belonging to a language so files can be deleted cleanly."""
        prefix = f"{lang}_"
        with self._lock:
            to_remove = [k for k in self.voices if k.startswith(prefix) or k == LANGUAGES[lang]["piper_voice"]]
            for key in to_remove:
                self.voices.pop(key, None)

    @staticmethod
    def clamp_speed(speed: float) -> float:
        """Clamp user speech-speed multiplier safely between 0.25x and 2.0x."""
        return max(0.25, min(2.0, float(speed)))

    def synthesize_wav_bytes(
        self,
        text: str,
        lang: str,
        speed: float = 1.0,
        voice_profile: str = "female_1",
    ) -> tuple[bytes, float]:
        """Synthesize text at the requested speech speed and voice profile."""
        clean_text = text.strip()
        if not clean_text or LANGUAGES[lang]["piper_voice"] is None:
            return b"", 0.0

        prof = get_voice_profile(lang, voice_profile)
        voice_name = str(prof["voice"])
        speaker_id = prof["speaker_id"]
        pitch = float(prof["pitch"] or 0.0)

        # Fallback gracefully to base language voice if dedicated profile file wasn't downloaded
        if not self._voice_files_exist(voice_name):
            voice_name = str(LANGUAGES[lang]["piper_voice"])
            speaker_id = None
            pitch = {"female_1": 0.0, "female_2": 2.0, "male_1": -4.5, "male_2": -6.0}.get(voice_profile, 0.0)

        clamped = self.clamp_speed(speed)
        buf = io.BytesIO()
        t0 = time.perf_counter()
        with self._lock:
            voice, cfg = self._get_or_load_model(voice_name, lang)
            # Dynamic multi-speaker detection for optional regional packs without custom map
            if speaker_id is None and int(cfg.get("num_speakers", 1)) > 1:
                smap = cfg.get("speaker_id_map", {})
                f_ids = [sid for k, sid in smap.items() if "f_" in k]
                m_ids = [sid for k, sid in smap.items() if "m_" in k]
                if voice_profile == "female_1" and f_ids:
                    speaker_id, pitch = f_ids[0], 0.0
                elif voice_profile == "female_2" and len(f_ids) > 1:
                    speaker_id, pitch = f_ids[1], 0.0
                elif voice_profile == "male_1" and m_ids:
                    speaker_id, pitch = m_ids[0], 0.0
                elif voice_profile == "male_2" and len(m_ids) > 1:
                    speaker_id, pitch = m_ids[1], 0.0
                else:
                    speaker_id = 0

            syn_config = SynthesisConfig(
                speaker_id=speaker_id,
                volume=1.0,
                length_scale=1.0 / clamped,
                noise_scale=0.667,
                noise_w_scale=0.8,
            )
            with wave.open(buf, "wb") as wf:
                voice.synthesize_wav(clean_text, wf, syn_config=syn_config)

        wav_bytes = _apply_pitch_shift(buf.getvalue(), pitch)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return wav_bytes, elapsed_ms
