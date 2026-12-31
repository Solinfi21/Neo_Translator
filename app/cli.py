"""Interactive terminal Push-to-Talk & text test runner for Neo Translator."""

from __future__ import annotations

import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
os.environ["TRANSFORMERS_NO_ADVISORY_WARNINGS"] = "1"

from app.audio_io import PushToTalkRecorder, play_wav_bytes
from app.config import LANGUAGES
from app.pipeline import TranslatorEngine


def main() -> None:
    print("Loading Neo Translator offline models into RAM...")
    engine = TranslatorEngine()
    recorder = PushToTalkRecorder()
    lang_a: str | None = None
    lang_b: str | None = None

    def sync_pair(installed_now: dict[str, dict[str, object]]) -> None:
        nonlocal lang_a, lang_b
        codes = list(installed_now.keys())
        if len(codes) < 2:
            lang_a = codes[0] if codes else None
            lang_b = None
            return
        if lang_a not in installed_now:
            lang_a = codes[0]
        if lang_b not in installed_now or lang_b == lang_a:
            lang_b = next((c for c in codes if c != lang_a), None)

    def show_help() -> None:
        installed_now = engine.pack_manager.get_installed_languages()
        sync_pair(installed_now)
        print()
        if not installed_now:
            print("Installed languages: NONE (install 2 languages to start)")
        else:
            print(f"Installed languages: {', '.join(installed_now.keys())}")
            if lang_a and lang_b:
                print(f"Active pair: {installed_now[lang_a]['name']} <-> {installed_now[lang_b]['name']}")
                print(f"  [a] Speak {installed_now[lang_a]['name']} -> {installed_now[lang_b]['name']}")
                print(f"  [b] Speak {installed_now[lang_b]['name']} -> {installed_now[lang_a]['name']}")
        print("  [i] Install language pack")
        print("  [p] Switch language pair")
        print("  [t] Translate text")
        print("  [q] Quit\n")

    show_help()
    while True:
        cmd = input("Command (a/b/i/p/t/q): ").strip().lower()
        if cmd == "q":
            break
        installed_now = engine.pack_manager.get_installed_languages()
        sync_pair(installed_now)

        if cmd == "i":
            available = [f"{code} ({meta['name']})" for code, meta in LANGUAGES.items()]
            print("Available languages:", ", ".join(available))
            code = input("Enter language code to install (e.g. ta, hi, en): ").strip().lower()
            if code not in LANGUAGES:
                print("Invalid language code.\n")
                continue
            try:
                print(f"Installing {LANGUAGES[code]['name']}...")
                engine.pack_manager.install(code)
                print(f"Installed {LANGUAGES[code]['name']} successfully!\n")
            except Exception as exc:
                print(f"Install failed: {exc}\n")
            show_help()
        elif cmd == "p":
            if len(installed_now) < 2:
                print("Please install at least 2 languages first using [i].\n")
                continue
            pair = input(f"Enter pair from ({', '.join(installed_now.keys())}): ").strip().lower().split()
            if len(pair) == 2 and all(c in installed_now for c in pair) and pair[0] != pair[1]:
                lang_a, lang_b = pair[0], pair[1]
            else:
                print("Invalid pair. Example: ta en")
            show_help()
        elif cmd in ("a", "b"):
            if not (lang_a and lang_b):
                print("Please install at least 2 languages first using [i] or start_app.bat.\n")
                continue
            src_lang = lang_a if cmd == "a" else lang_b
            tgt_lang = lang_b if cmd == "a" else lang_a
            print(f"Recording {installed_now[src_lang]['name']}... Press Enter when finished.")
            recorder.start()
            input()
            audio = recorder.stop()
            res, wav = engine.translate_audio(audio, src_lang, tgt_lang=tgt_lang)
            print(f"Source ({res.src_lang}): {res.source_text}")
            print(f"Target ({res.tgt_lang}): {res.translated_text}")
            print(
                f"Metrics [{res.route}]: ASR={res.asr_ms:.0f}ms | "
                f"NMT={res.nmt_ms:.0f}ms | TTS={res.tts_ms:.0f}ms | "
                f"Total={res.total_ms:.0f}ms | RAM={res.ram_mb:.0f}MB\n"
            )
            if wav:
                play_wav_bytes(wav)
        elif cmd == "t":
            if len(installed_now) < 2:
                print("Please install at least 2 languages first using [i] or start_app.bat.\n")
                continue
            src = input(f"Source lang ({'/'.join(installed_now.keys())}): ").strip().lower()
            tgt = input(f"Target lang ({'/'.join(installed_now.keys())}): ").strip().lower()
            if src not in installed_now or tgt not in installed_now or src == tgt:
                print("Invalid or uninstalled language codes.\n")
                continue
            txt = input("Text: ").strip()
            res, wav = engine.translate_text(txt, src, tgt_lang=tgt)
            print(f"Target ({res.tgt_lang}): {res.translated_text}")
            print(
                f"Metrics [{res.route}]: NMT={res.nmt_ms:.0f}ms | "
                f"TTS={res.tts_ms:.0f}ms | Total={res.total_ms:.0f}ms | RAM={res.ram_mb:.0f}MB\n"
            )
            if wav:
                play_wav_bytes(wav)


if __name__ == "__main__":
    main()
