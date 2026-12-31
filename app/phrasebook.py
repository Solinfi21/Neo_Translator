"""Offline Tourism Phrasebook for instant zero-latency common phrases."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Optional

from app.config import LANGUAGES, PHRASEBOOK_PATH, default_target_lang


def _normalize(text: str) -> str:
    """Normalize punctuation and whitespace for exact/near-exact phrase lookup."""
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"[।?!.,¿¡\"'`]+", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


class TourismPhrasebook:
    """Loads curated HI/EN/ES tourism phrases for 0ms lookup across any language pair."""

    def __init__(self, path: Path = PHRASEBOOK_PATH) -> None:
        self.path = path
        self.entries: list[dict[str, str]] = []
        self._index: dict[tuple[str, str], dict[str, str]] = {}
        self.reload()

    def reload(self) -> None:
        if not self.path.exists():
            self.entries = []
            self._index = {}
            return
        with self.path.open("r", encoding="utf-8") as f:
            self.entries = json.load(f)
        self._index = {}
        for item in self.entries:
            for lang in LANGUAGES:
                if lang in item and item[lang]:
                    self._index[(lang, _normalize(item[lang]))] = item

    def lookup(
        self,
        text: str,
        src_lang: str,
        tgt_lang: Optional[str] = None,
    ) -> Optional[str]:
        """Return exact normalized tourism translation for tgt_lang if available, else None."""
        target = tgt_lang or default_target_lang(src_lang)
        item = self._index.get((src_lang, _normalize(text)))
        if item is None:
            return None
        return item.get(target)

    def list_by_category(self) -> list[dict[str, str]]:
        return self.entries
