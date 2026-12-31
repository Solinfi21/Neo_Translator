"""On-demand offline language pack installer and uninstaller."""

from __future__ import annotations

import gc
import http.client
import json
import os
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

from app.config import DATA_DIR, ENABLED_PACKS_PATH, LANGUAGES, PIPER_DIR, VOICE_PROFILES

if TYPE_CHECKING:
    from app.tts import OfflineTTS

PIPER_VOICES_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"


def _voices_for_code(code: str) -> set[str]:
    meta = LANGUAGES.get(code)
    names: set[str] = set()
    if meta and meta.get("piper_voice"):
        names.add(str(meta["piper_voice"]))
    for prof in VOICE_PROFILES.get(code, {}).values():
        v = prof.get("voice")
        if v:
            names.add(str(v))
    return names


class LanguagePackManager:
    """Manages optional offline language packs (download, verify, uninstall)."""

    def __init__(self, piper_dir: Path = PIPER_DIR, state_path: Path = ENABLED_PACKS_PATH) -> None:
        self.piper_dir = piper_dir
        self.state_path = state_path
        self.piper_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if self.piper_dir == PIPER_DIR:
            self._purge_preinstalled_once()

    def _purge_preinstalled_once(self) -> None:
        marker = self.piper_dir / ".zero_preinstall_done"
        if marker.exists():
            return
        protected_codes: set[str] = set()
        accounts_path = DATA_DIR / "accounts.json"
        if accounts_path.exists():
            try:
                rows = json.loads(accounts_path.read_text(encoding="utf-8"))
                if isinstance(rows, list):
                    for acc in rows:
                        if isinstance(acc, dict):
                            for key in ("base_lang", "target_lang"):
                                val = acc.get(key)
                                if isinstance(val, str) and val in LANGUAGES:
                                    protected_codes.add(val)
            except Exception:
                pass

        protected_voices: set[str] = set()
        for code in protected_codes:
            protected_voices.update(_voices_for_code(code))

        for entry in list(self.piper_dir.iterdir()):
            if not entry.is_file() or entry.name == marker.name:
                continue
            stem = entry.name
            matched_ext = False
            for ext in (".onnx.json", ".onnx.part", ".onnx", ".part"):
                if stem.endswith(ext):
                    stem = stem[: -len(ext)]
                    matched_ext = True
                    break
            if matched_ext and stem not in protected_voices:
                entry.unlink(missing_ok=True)

        enabled = self._read_enabled_packs()
        filtered = enabled & protected_codes
        if filtered != enabled:
            self._write_enabled_packs(filtered)

        marker.write_text("cleaned\n", encoding="utf-8")

    def _read_enabled_packs(self) -> set[str]:
        if not self.state_path.exists():
            return set()
        try:
            with self.state_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            return {c for c in data if c in LANGUAGES}
        except Exception:
            return set()

    def _write_enabled_packs(self, codes: set[str]) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(sorted(codes), f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.state_path)

    def is_installed(self, code: str) -> bool:
        meta = LANGUAGES.get(code)
        if not meta:
            return False
        voice = meta["piper_voice"]
        if voice is None:
            return code in self._read_enabled_packs()
        onnx = self.piper_dir / f"{voice}.onnx"
        cfg = self.piper_dir / f"{voice}.onnx.json"
        return onnx.exists() and cfg.exists()

    def list_catalog(self) -> list[dict[str, object]]:
        items: list[dict[str, object]] = []
        for code, meta in LANGUAGES.items():
            items.append(
                {
                    "code": code,
                    "name": meta["name"],
                    "native_name": meta["native_name"],
                    "hindi_name": meta["hindi_name"],
                    "core": meta["core"],
                    "installed": self.is_installed(code),
                    "size_mb": meta["size_mb"],
                    "has_asr": meta["has_asr"],
                    "has_tts": meta["has_tts"],
                }
            )
        return items

    def get_installed_languages(self) -> dict[str, dict[str, object]]:
        return {
            item["code"]: item  # type: ignore[misc]
            for item in self.list_catalog()
            if item["installed"]
        }

    def _download_file(self, url: str, dest: Path) -> None:
        tmp = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "OfflineTranslator/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=45) as resp, tmp.open("wb") as out:
                while True:
                    chunk = resp.read(1024 * 128)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(tmp, dest)
        except Exception:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            raise

    def install(self, code: str) -> dict[str, object]:
        if code not in LANGUAGES:
            raise ValueError(f"Unsupported language code: {code}")
        meta = LANGUAGES[code]

        with self._lock:
            if self.is_installed(code):
                return next(item for item in self.list_catalog() if item["code"] == code)

            repo_path = meta["piper_repo_path"]
            voice = meta["piper_voice"]
            if repo_path and voice:
                onnx_dest = self.piper_dir / f"{voice}.onnx"
                cfg_dest = self.piper_dir / f"{voice}.onnx.json"
                base_url = f"{PIPER_VOICES_BASE_URL}{repo_path}"
                try:
                    if not onnx_dest.exists():
                        self._download_file(base_url, onnx_dest)
                    if not cfg_dest.exists():
                        self._download_file(f"{base_url}.json", cfg_dest)
                except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
                    raise RuntimeError(
                        f"भाषा पैक इंस्टॉल करने के लिए इंटरनेट कनेक्शन की आवश्यकता है। कृपया इंटरनेट जाँचें। ({exc})"
                    ) from exc
            else:
                enabled = self._read_enabled_packs()
                enabled.add(code)
                self._write_enabled_packs(enabled)

        return next(item for item in self.list_catalog() if item["code"] == code)

    def uninstall(self, code: str, tts: OfflineTTS | None = None) -> dict[str, object]:
        if code not in LANGUAGES:
            raise ValueError(f"Unsupported language code: {code}")
        meta = LANGUAGES[code]
        if meta["core"]:
            raise ValueError(f"{meta['hindi_name']} मुख्य भाषा है, इसे अनइंस्टॉल नहीं किया जा सकता।")

        with self._lock:
            if tts is not None:
                tts.unload_voice(code)
                gc.collect()

            for voice in _voices_for_code(code):
                (self.piper_dir / f"{voice}.onnx").unlink(missing_ok=True)
                (self.piper_dir / f"{voice}.onnx.json").unlink(missing_ok=True)
                (self.piper_dir / f"{voice}.onnx.part").unlink(missing_ok=True)

            enabled = self._read_enabled_packs()
            if code in enabled:
                enabled.discard(code)
                self._write_enabled_packs(enabled)

        return next(item for item in self.list_catalog() if item["code"] == code)
