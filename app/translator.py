"""Offline Neural Machine Translation (NMT) using CTranslate2 INT8 NLLB-200."""

from __future__ import annotations

import os
import re
import threading
import time
import warnings
from pathlib import Path

os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
warnings.filterwarnings("ignore", category=UserWarning)

import ctranslate2
from transformers import AutoTokenizer, logging as transformers_logging

transformers_logging.set_verbosity_error()

from app.config import CPU_THREADS, LANGUAGES, NLLB_DIR

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[।.?!])\s+")


class OfflineTranslator:
    """Direct Hindi <-> Spanish translation powered by CTranslate2 INT8 NLLB-200."""

    def __init__(self, model_dir: Path = NLLB_DIR, cpu_threads: int = CPU_THREADS) -> None:
        if not model_dir.exists():
            raise FileNotFoundError(
                f"NLLB CTranslate2 model not found at {model_dir}. "
                f"Run `python scripts/setup_models.py` first."
            )
        self.model_dir = model_dir
        self._lock = threading.Lock()
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(model_dir),
            local_files_only=True,
            use_fast=False,
        )
        self.translator = ctranslate2.Translator(
            str(model_dir),
            device="cpu",
            intra_threads=cpu_threads,
            inter_threads=1,
        )

    def _translate_chunks(self, chunks: list[str], src_lang: str, tgt_lang: str) -> list[str]:
        src_nllb = LANGUAGES[src_lang]["nllb_code"]
        tgt_nllb = LANGUAGES[tgt_lang]["nllb_code"]
        with self._lock:
            self.tokenizer.src_lang = src_nllb
            tokenized_batch = [
                self.tokenizer.convert_ids_to_tokens(self.tokenizer.encode(chunk))
                for chunk in chunks
            ]
            target_prefixes = [[tgt_nllb] for _ in chunks]
            results = self.translator.translate_batch(
                tokenized_batch,
                target_prefix=target_prefixes,
                beam_size=1,
                max_decoding_length=256,
            )
            translated_chunks: list[str] = []
            for res in results:
                tokens = res.hypotheses[0]
                if tokens and tokens[0] == tgt_nllb:
                    tokens = tokens[1:]
                token_ids = self.tokenizer.convert_tokens_to_ids(tokens)
                decoded = self.tokenizer.decode(token_ids, skip_special_tokens=True).strip()
                translated_chunks.append(decoded)
        return translated_chunks

    def translate_many(self, texts: list[str], src_lang: str, tgt_lang: str) -> list[str]:
        """Batch-translate a list of independent short sentences."""
        if not texts:
            return []
        if src_lang == tgt_lang:
            return list(texts)
        return self._translate_chunks([t.strip() for t in texts], src_lang, tgt_lang)

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> tuple[str, float]:
        """Translate text directly between supported languages."""
        clean_text = text.strip()
        if not clean_text:
            return "", 0.0
        if src_lang == tgt_lang:
            return clean_text, 0.0

        t0 = time.perf_counter()
        chunks = [c.strip() for c in _SENTENCE_SPLIT_RE.split(clean_text) if c.strip()]
        if not chunks:
            chunks = [clean_text]

        translated_chunks = [c for c in self._translate_chunks(chunks, src_lang, tgt_lang) if c]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return " ".join(translated_chunks).strip(), elapsed_ms
