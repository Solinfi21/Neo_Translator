"""Configuration, paths, and language catalog for the offline translator."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "models"
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"

MODELS_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

# Language catalog across Whisper, NLLB-200, and Piper TTS.
# Zero pre-installed languages: users choose & install their base + target languages on first login.
LANGUAGES = {
    "hi": {
        "name": "Hindi",
        "native_name": "हिन्दी",
        "hindi_name": "हिन्दी",
        "whisper_code": "hi",
        "nllb_code": "hin_Deva",
        "piper_voice": "hi_IN-priyamvada-medium",
        "piper_repo_path": "hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx",
        "size_mb": 61,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "en": {
        "name": "English",
        "native_name": "English",
        "hindi_name": "अंग्रेज़ी",
        "whisper_code": "en",
        "nllb_code": "eng_Latn",
        "piper_voice": "en_US-lessac-medium",
        "piper_repo_path": "en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "size_mb": 60,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "bn": {
        "name": "Bengali",
        "native_name": "বাংলা",
        "hindi_name": "बंगाली",
        "whisper_code": "bn",
        "nllb_code": "ben_Beng",
        "piper_voice": "bn_BD-google-medium",
        "piper_repo_path": "bn/bn_BD/google/medium/bn_BD-google-medium.onnx",
        "size_mb": 73,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "mr": {
        "name": "Marathi",
        "native_name": "मराठी",
        "hindi_name": "मराठी",
        "whisper_code": "mr",
        "nllb_code": "mar_Deva",
        "piper_voice": "mr_IN-google-medium",
        "piper_repo_path": "mr/mr_IN/google/medium/mr_IN-google-medium.onnx",
        "size_mb": 73,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "te": {
        "name": "Telugu",
        "native_name": "తెలుగు",
        "hindi_name": "तेलुगु",
        "whisper_code": "te",
        "nllb_code": "tel_Telu",
        "piper_voice": "te_IN-google-medium",
        "piper_repo_path": "te/te_IN/google/medium/te_IN-google-medium.onnx",
        "size_mb": 73,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "ta": {
        "name": "Tamil",
        "native_name": "தமிழ்",
        "hindi_name": "तमिल",
        "whisper_code": "ta",
        "nllb_code": "tam_Taml",
        "piper_voice": "ta_IN-google-medium",
        "piper_repo_path": "ta/ta_IN/google/medium/ta_IN-google-medium.onnx",
        "size_mb": 73,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "gu": {
        "name": "Gujarati",
        "native_name": "ગુજરાતી",
        "hindi_name": "गुजराती",
        "whisper_code": "gu",
        "nllb_code": "guj_Gujr",
        "piper_voice": "gu_IN-google-medium",
        "piper_repo_path": "gu/gu_IN/google/medium/gu_IN-google-medium.onnx",
        "size_mb": 73,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "ur": {
        "name": "Urdu",
        "native_name": "اردو",
        "hindi_name": "उर्दू",
        "whisper_code": "ur",
        "nllb_code": "urd_Arab",
        "piper_voice": "ur_PK-aegis_female-medium",
        "piper_repo_path": "ur/ur_PK/aegis_female/medium/ur_PK-aegis_female-medium.onnx",
        "size_mb": 61,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "kn": {
        "name": "Kannada",
        "native_name": "ಕನ್ನಡ",
        "hindi_name": "कन्नड़",
        "whisper_code": "kn",
        "nllb_code": "kan_Knda",
        "piper_voice": "kn_IN-google-medium",
        "piper_repo_path": "kn/kn_IN/google/medium/kn_IN-google-medium.onnx",
        "size_mb": 73,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "or": {
        "name": "Odia",
        "native_name": "ଓଡ଼ିଆ",
        "hindi_name": "ओडिया",
        "whisper_code": None,
        "nllb_code": "ory_Orya",
        "piper_voice": "or_IN-rasa_female-medium",
        "piper_repo_path": "or/or_IN/rasa_female/medium/or_IN-rasa_female-medium.onnx",
        "size_mb": 60,
        "core": False,
        "has_asr": False,
        "has_tts": True,
    },
    "ml": {
        "name": "Malayalam",
        "native_name": "മലയാളം",
        "hindi_name": "मलयालम",
        "whisper_code": "ml",
        "nllb_code": "mal_Mlym",
        "piper_voice": "ml_IN-meera-medium",
        "piper_repo_path": "ml/ml_IN/meera/medium/ml_IN-meera-medium.onnx",
        "size_mb": 60,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "pa": {
        "name": "Punjabi",
        "native_name": "ਪੰਜਾਬੀ",
        "hindi_name": "पंजाबी",
        "whisper_code": "pa",
        "nllb_code": "pan_Guru",
        "piper_voice": None,
        "piper_repo_path": None,
        "size_mb": 0,
        "core": False,
        "has_asr": True,
        "has_tts": False,
    },
    "as": {
        "name": "Assamese",
        "native_name": "অসমীয়া",
        "hindi_name": "असमिया",
        "whisper_code": "as",
        "nllb_code": "asm_Beng",
        "piper_voice": "as_IN-rasa_female-medium",
        "piper_repo_path": "as/as_IN/rasa_female/medium/as_IN-rasa_female-medium.onnx",
        "size_mb": 60,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
    "es": {
        "name": "Spanish",
        "native_name": "Español",
        "hindi_name": "स्पेनिश",
        "whisper_code": "es",
        "nllb_code": "spa_Latn",
        "piper_voice": "es_ES-davefx-medium",
        "piper_repo_path": "es/es_ES/davefx/medium/es_ES-davefx-medium.onnx",
        "size_mb": 60,
        "core": False,
        "has_asr": True,
        "has_tts": True,
    },
}


def default_target_lang(src_lang: str) -> str:
    return "en" if src_lang == "hi" else "hi"


# 4 voice profiles per language: 2 Female + 2 Male
VOICE_PROFILE_IDS = ("female_1", "female_2", "male_1", "male_2")

VOICE_PROFILES = {
    "hi": {
        "female_1": {"label": "Female 1 (Priyamvada)", "voice": "hi_IN-priyamvada-medium", "speaker_id": None, "pitch": 0.0},
        "female_2": {"label": "Female 2 (Bright)", "voice": "hi_IN-priyamvada-medium", "speaker_id": None, "pitch": 2.0},
        "male_1": {"label": "Male 1 (Pratham)", "voice": "hi_IN-pratham-medium", "speaker_id": None, "pitch": 0.0},
        "male_2": {"label": "Male 2 (Rohan)", "voice": "hi_IN-rohan-medium", "speaker_id": None, "pitch": 0.0},
    },
    "en": {
        "female_1": {"label": "Female 1 (Lessac)", "voice": "en_US-lessac-medium", "speaker_id": None, "pitch": 0.0},
        "female_2": {"label": "Female 2 (Amy)", "voice": "en_US-amy-medium", "speaker_id": None, "pitch": 0.0},
        "male_1": {"label": "Male 1 (Ryan)", "voice": "en_US-ryan-medium", "speaker_id": None, "pitch": 0.0},
        "male_2": {"label": "Male 2 (Joe)", "voice": "en_US-joe-medium", "speaker_id": None, "pitch": 0.0},
    },
    "gu": {
        "female_1": {"label": "Female 1", "voice": "gu_IN-google-medium", "speaker_id": 0, "pitch": 0.0},
        "female_2": {"label": "Female 2", "voice": "gu_IN-google-medium", "speaker_id": 1, "pitch": 0.0},
        "male_1": {"label": "Male 1", "voice": "gu_IN-google-medium", "speaker_id": 19, "pitch": 0.0},
        "male_2": {"label": "Male 2", "voice": "gu_IN-google-medium", "speaker_id": 21, "pitch": 0.0},
    },
    "kn": {
        "female_1": {"label": "Female 1", "voice": "kn_IN-google-medium", "speaker_id": 0, "pitch": 0.0},
        "female_2": {"label": "Female 2", "voice": "kn_IN-google-medium", "speaker_id": 3, "pitch": 0.0},
        "male_1": {"label": "Male 1", "voice": "kn_IN-google-medium", "speaker_id": 22, "pitch": 0.0},
        "male_2": {"label": "Male 2", "voice": "kn_IN-google-medium", "speaker_id": 21, "pitch": 0.0},
    },
    "mr": {
        "female_1": {"label": "Female 1", "voice": "mr_IN-google-medium", "speaker_id": 0, "pitch": 0.0},
        "female_2": {"label": "Female 2", "voice": "mr_IN-google-medium", "speaker_id": 1, "pitch": 0.0},
        "male_1": {"label": "Male 1", "voice": "mr_IN-google-medium", "speaker_id": 1, "pitch": -4.5},
        "male_2": {"label": "Male 2", "voice": "mr_IN-google-medium", "speaker_id": 4, "pitch": -6.0},
    },
}


def get_voice_profile(lang: str, profile_id: str) -> dict[str, object]:
    """Return concrete voice config (voice model, speaker_id, pitch) for any language."""
    pid = profile_id if profile_id in VOICE_PROFILE_IDS else "female_1"
    if lang in VOICE_PROFILES:
        return VOICE_PROFILES[lang][pid]
    base_voice = LANGUAGES[lang]["piper_voice"]
    defaults = {
        "female_1": {"label": "Female 1", "voice": base_voice, "speaker_id": None, "pitch": 0.0},
        "female_2": {"label": "Female 2", "voice": base_voice, "speaker_id": None, "pitch": 2.0},
        "male_1": {"label": "Male 1", "voice": base_voice, "speaker_id": None, "pitch": -4.5},
        "male_2": {"label": "Male 2", "voice": base_voice, "speaker_id": None, "pitch": -6.0},
    }
    return defaults[pid]


def list_voice_options(lang: str) -> list[dict[str, str]]:
    """List the 4 voice options (2 Female + 2 Male) for UI selection."""
    return [
        {"id": pid, "label": str(get_voice_profile(lang, pid)["label"])}
        for pid in VOICE_PROFILE_IDS
    ]


def _resolve_whisper_size() -> str:
    env_size = os.environ.get("TRANSLATOR_WHISPER_SIZE")
    if env_size:
        return env_size
    for candidate in ("small", "base", "tiny"):
        if (MODELS_DIR / "whisper" / candidate / "model.bin").exists():
            return candidate
    return "base"


WHISPER_MODEL_SIZE = _resolve_whisper_size()
WHISPER_DIR = MODELS_DIR / "whisper" / WHISPER_MODEL_SIZE
NLLB_DIR = MODELS_DIR / "nllb-200-distilled-600M-int8"
PIPER_DIR = MODELS_DIR / "piper"
ENABLED_PACKS_PATH = MODELS_DIR / "enabled_packs.json"
PHRASEBOOK_PATH = DATA_DIR / "tourism_phrasebook.json"

# Runtime tuning for 8GB RAM / 4-core CPU
CPU_THREADS = min(4, os.cpu_count() or 4)
SAMPLE_RATE = 16000
CHANNELS = 1

# Camera OCR hardware profiles (5 MP - 8 MP handheld module targets)
CAMERA_PROFILES = {
    "5mp": {"label": "5 MP (2560×1920)", "width": 2560, "height": 1920, "megapixels": 5.0},
    "8mp": {"label": "8 MP (3264×2448)", "width": 3264, "height": 2448, "megapixels": 8.0},
}

# Offline Tesseract OCR language codes matching LANGUAGES keys
TESSERACT_LANG_CODES = {
    "hi": "hin",
    "en": "eng",
    "bn": "ben",
    "mr": "mar",
    "te": "tel",
    "ta": "tam",
    "gu": "guj",
    "ur": "urd",
    "kn": "kan",
    "or": "ori",
    "ml": "mal",
    "pa": "pan",
    "as": "asm",
    "es": "spa",
}
