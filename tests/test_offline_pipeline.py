"""Automated verification and latency benchmark for the offline translator pipeline."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from app.audio_io import wav_bytes_to_pcm_float
from app.language_manager import LanguagePackManager
from app.phrasebook import TourismPhrasebook
from app.pipeline import TranslatorEngine


def test_phrasebook_and_pack_manager() -> None:
    pb = TourismPhrasebook()
    assert len(pb.entries) >= 10
    hit_en = pb.lookup("नमस्ते, क्या आप मेरी मदद कर सकते हैं", "hi", "en")
    assert hit_en is not None and "help" in hit_en.lower()
    hit_hi = pb.lookup("Where is the bathroom?", "en", "hi")
    assert hit_hi is not None and "शौचालय" in hit_hi
    print("[PASS] TourismPhrasebook lookup verified (HI/EN).")

    # Isolated zero-preinstalled pack manager test (does not mutate live models/piper/)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        mgr = LanguagePackManager(piper_dir=tmp_path / "piper", state_path=tmp_path / "enabled_packs.json")
        catalog = mgr.list_catalog()
        assert len(catalog) == 14
        assert all(not item["core"] for item in catalog), "Expected zero core/locked languages"
        assert len(mgr.get_installed_languages()) == 0, "Expected zero pre-installed languages"
        mgr.install("pa")
        assert mgr.is_installed("pa")
        mgr.uninstall("pa")
        assert not mgr.is_installed("pa")

    # Live catalog contract check
    live_mgr = LanguagePackManager()
    live_catalog = live_mgr.list_catalog()
    assert len(live_catalog) == 14
    assert all(not item["core"] for item in live_catalog)
    print("[PASS] LanguagePackManager zero-preinstall & install/uninstall verified.")


def test_end_to_end_pipeline() -> None:
    engine = TranslatorEngine()
    assert engine.asr.model is not None, "Whisper ASR model failed to load"

    # Offline NLLB-200 works even when zero Piper voice packs are installed
    hi_sentence = "मुझे कल सुबह सात बजे रेलवे स्टेशन के लिए एक टैक्सी चाहिए।"
    nmt_en, nmt_en_ms = engine.translator.translate(hi_sentence, "hi", "en")
    assert nmt_en, "Expected non-empty NLLB-200 HI->EN translation"
    en_sentence = "I need a quiet hotel room near the train station for two nights."
    nmt_hi, nmt_hi_ms = engine.translator.translate(en_sentence, "en", "hi")
    assert nmt_hi, "Expected non-empty NLLB-200 EN->HI translation"
    print(f"[PASS] Offline NLLB-200 verified: HI->EN ({nmt_en_ms:.0f}ms), EN->HI ({nmt_hi_ms:.0f}ms)")

    if not (engine.pack_manager.is_installed("hi") and engine.pack_manager.is_installed("en")):
        try:
            engine.speak_text("Hello", "en")
            raise AssertionError("Expected FileNotFoundError when 'en' pack is uninstalled")
        except FileNotFoundError:
            pass
        print("[SKIP] HI/EN TTS & Speech-to-Speech roundtrip skipped (zero pre-installed packs active).")
        return

    # 1. Text -> NMT -> TTS (HI <-> EN when installed)
    res_en, wav_en = engine.translate_text(hi_sentence, "hi", tgt_lang="en")
    assert res_en.translated_text, "Expected non-empty English translation"
    assert len(wav_en) > 1000, "Expected valid English WAV output"
    print(f"[HI->EN Text] {hi_sentence} => {res_en.translated_text} ({res_en.total_ms:.0f} ms)")

    res_hi, wav_hi = engine.translate_text(en_sentence, "en", tgt_lang="hi")
    assert res_hi.translated_text, "Expected non-empty Hindi translation"
    assert len(wav_hi) > 1000, "Expected valid Hindi WAV output"
    print(f"[EN->HI Text] {en_sentence} => {res_hi.translated_text} ({res_hi.total_ms:.0f} ms)")

    # 1b. Voice speed & 2 Male / 2 Female voice profile check
    _, slow_wav = engine.translate_text(hi_sentence, "hi", tgt_lang="en", speed=0.25)
    _, fast_wav = engine.translate_text(hi_sentence, "hi", tgt_lang="en", speed=2.0)
    assert len(slow_wav) > len(fast_wav) * 2.5, (
        f"Expected 0.25x WAV ({len(slow_wav)}B) to be significantly longer than 2.0x WAV ({len(fast_wav)}B)"
    )
    print(f"[PASS] Voice speed verified: 0.25x={len(slow_wav)}B > 2.0x={len(fast_wav)}B")

    for pid in ("female_1", "female_2", "male_1", "male_2"):
        w_en, _ = engine.speak_text("Hello friend.", "en", voice_profile=pid)
        w_hi, _ = engine.speak_text("नमस्ते दोस्त।", "hi", voice_profile=pid)
        assert len(w_en) > 1000 and len(w_hi) > 1000, f"Voice profile {pid} failed"
    mr_phrases = engine.get_phrases_for_lang("mr") if engine.pack_manager.is_installed("mr") else []
    assert not mr_phrases or len(mr_phrases) >= 10
    print("[PASS] 2 Male / 2 Female voices (HI/EN) & phrase localization verified.")

    # 2. Full Speech-to-Speech Roundtrip (Synthesized Speech -> ASR -> NMT -> TTS)
    en_audio, _ = wav_bytes_to_pcm_float(wav_en)
    s2s_hi, s2s_wav_hi = engine.translate_audio(en_audio, "en", tgt_lang="hi")
    assert s2s_hi.source_text and s2s_hi.translated_text and len(s2s_wav_hi) > 1000
    print(
        f"[EN->HI Speech2Speech] ASR='{s2s_hi.source_text}' => '{s2s_hi.translated_text}' "
        f"(ASR={s2s_hi.asr_ms:.0f}ms, NMT={s2s_hi.nmt_ms:.0f}ms, TTS={s2s_hi.tts_ms:.0f}ms, "
        f"Total={s2s_hi.total_ms:.0f}ms, RAM={s2s_hi.ram_mb:.0f}MB)"
    )

    hi_audio, _ = wav_bytes_to_pcm_float(wav_hi)
    s2s_en, s2s_wav_en = engine.translate_audio(hi_audio, "hi", tgt_lang="en")
    assert s2s_en.source_text and s2s_en.translated_text and len(s2s_wav_en) > 1000
    print(
        f"[HI->EN Speech2Speech] ASR='{s2s_en.source_text}' => '{s2s_en.translated_text}' "
        f"(ASR={s2s_en.asr_ms:.0f}ms, NMT={s2s_en.nmt_ms:.0f}ms, TTS={s2s_en.tts_ms:.0f}ms, "
        f"Total={s2s_en.total_ms:.0f}ms, RAM={s2s_en.ram_mb:.0f}MB)"
    )

    # 3. Continuous Listen Auto-Detect (Option A: Lang A <-> Lang B)
    auto_hi, auto_wav_hi = engine.translate_auto_audio(en_audio, "hi", "en")
    assert auto_hi.src_lang == "en" and auto_hi.tgt_lang == "hi" and auto_hi.translated_text
    assert len(auto_wav_hi) > 1000
    auto_en, auto_wav_en = engine.translate_auto_audio(hi_audio, "hi", "en")
    assert auto_en.src_lang == "hi" and auto_en.tgt_lang == "en" and auto_en.translated_text
    assert len(auto_wav_en) > 1000
    print(
        f"[PASS] Listen Auto-Detect verified: EN->{auto_hi.tgt_lang} and HI->{auto_en.tgt_lang}"
    )


if __name__ == "__main__":
    test_phrasebook_and_pack_manager()
    test_end_to_end_pipeline()
    print("\nALL OFFLINE PIPELINE TESTS PASSED!")
