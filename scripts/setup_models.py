"""One-time model downloader and setup script (cleans temporary HF cache after download)."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import BASE_DIR, LANGUAGES, MODELS_DIR, NLLB_DIR, PIPER_DIR
from app.language_manager import LanguagePackManager

TEMP_HF_CACHE = BASE_DIR / ".cache" / "hf"
os.environ["HF_HOME"] = str(TEMP_HF_CACHE)

from huggingface_hub import snapshot_download


def download_whisper(size: str) -> None:
    target = MODELS_DIR / "whisper" / size
    if (target / "model.bin").exists():
        print(f"[Whisper] Already exists: {target}")
        return
    repo_id = f"Systran/faster-whisper-{size}"
    print(f"[Whisper] Downloading {repo_id} -> {target} ...")
    target.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=repo_id,
        local_dir=str(target),
        allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.*"],
    )
    print(f"[Whisper] Done: {target}")


def download_nllb_int8() -> None:
    if (NLLB_DIR / "model.bin").exists() and (NLLB_DIR / "tokenizer.json").exists():
        print(f"[NLLB-200] Already exists: {NLLB_DIR}")
        return
    repo_id = "JustFrederik/nllb-200-distilled-600M-ct2-int8"
    print(f"[NLLB-200] Downloading quantized INT8 CTranslate2 model ({repo_id}) -> {NLLB_DIR} ...")
    NLLB_DIR.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=repo_id,
        local_dir=str(NLLB_DIR),
        allow_patterns=[
            "config.json",
            "model.bin",
            "sentencepiece.bpe.model",
            "shared_vocabulary.txt",
            "special_tokens_map.json",
            "tokenizer.json",
            "tokenizer_config.json",
        ],
    )
    print(f"[NLLB-200] Done: {NLLB_DIR}")


def download_piper_packs(codes: list[str]) -> None:
    manager = LanguagePackManager(PIPER_DIR)
    for code in codes:
        if manager.is_installed(code):
            print(f"[Piper] Already installed: {code} ({LANGUAGES[code]['name']})")
        else:
            print(f"[Piper] Installing {code} ({LANGUAGES[code]['name']}) ...")
            manager.install(code)
    print(f"[Piper] Done: {PIPER_DIR}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download offline models for the pocket translator.")
    parser.add_argument(
        "--whisper-size",
        choices=["tiny", "base", "small"],
        default="small",
        help="Whisper INT8 size (default: small for accurate Hindi Devanagari).",
    )
    parser.add_argument(
        "--langs",
        nargs="*",
        default=[],
        help="Optional language packs to pre-install (default: none — users choose languages after login).",
    )
    args = parser.parse_args()

    print(f"Models directory: {MODELS_DIR}")
    if args.langs:
        download_piper_packs(args.langs)
    else:
        print("[Piper] No languages pre-installed (users choose & install on first login).")
    download_whisper(args.whisper_size)
    download_nllb_int8()

    # Remove temporary HF cache after staging into models/
    cache_root = BASE_DIR / ".cache"
    if cache_root.exists():
        shutil.rmtree(cache_root, ignore_errors=True)
    print("\nAll offline models are ready! You can now run the app completely offline.")


if __name__ == "__main__":
    main()
