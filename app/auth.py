"""Offline local user authentication & 2-step language onboarding state."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.config import DATA_DIR, LANGUAGES

ACCOUNTS_PATH: Path = DATA_DIR / "accounts.json"
SESSION_PATH: Path = DATA_DIR / "session.json"

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,24}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
MOBILE_10_RE = re.compile(r"^\d{10}$")


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def _normalize_digits(value: str) -> str:
    return "".join(ch for ch in (value or "").strip() if ch.isdigit())


class AuthService:
    """Offline account registration, salted SHA-256 login, and per-user language setup."""

    def __init__(
        self,
        accounts_path: Path = ACCOUNTS_PATH,
        session_path: Path = SESSION_PATH,
    ) -> None:
        self.accounts_path = accounts_path
        self.session_path = session_path
        self._lock = threading.Lock()

    def _load_accounts(self) -> list[dict[str, object]]:
        if not self.accounts_path.exists():
            return []
        try:
            data = json.loads(self.accounts_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
        except Exception:
            pass
        return []

    def _save_accounts(self, accounts: list[dict[str, object]]) -> None:
        self.accounts_path.parent.mkdir(parents=True, exist_ok=True)
        self.accounts_path.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_session(self) -> Optional[str]:
        if not self.session_path.exists():
            return None
        try:
            data = json.loads(self.session_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                uid = str(data.get("username") or "").strip().lower()
                return uid or None
        except Exception:
            pass
        return None

    def _save_session(self, username: Optional[str]) -> None:
        if not username:
            if self.session_path.exists():
                try:
                    self.session_path.unlink()
                except Exception:
                    pass
            return
        self.session_path.parent.mkdir(parents=True, exist_ok=True)
        self.session_path.write_text(
            json.dumps({"username": username.strip().lower(), "updated_at": datetime.now().isoformat()}, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _public_user(account: dict[str, object]) -> dict[str, object]:
        base_lang = account.get("base_lang")
        target_lang = account.get("target_lang")
        return {
            "full_name": str(account.get("full_name") or ""),
            "username": str(account.get("username") or ""),
            "email": str(account.get("email") or ""),
            "mobile": str(account.get("mobile") or ""),
            "alt_mobile_1": str(account.get("alt_mobile_1") or ""),
            "alt_mobile_2": str(account.get("alt_mobile_2") or ""),
            "base_lang": str(base_lang) if base_lang else None,
            "target_lang": str(target_lang) if target_lang else None,
            "needs_language_setup": not (base_lang and target_lang),
            "setup_step": 1 if not base_lang else (2 if not target_lang else 0),
            "created_at": str(account.get("created_at") or ""),
        }

    def register(
        self,
        full_name: str,
        username: str,
        password: str,
        email: str = "",
        mobile: str = "",
        alt_mobile_1: str = "",
        alt_mobile_2: str = "",
    ) -> dict[str, object]:
        clean_name = (full_name or "").strip()
        clean_user = (username or "").strip().lower()
        clean_email = (email or "").strip().lower()
        clean_mobile = (mobile or "").strip()
        clean_alt1 = (alt_mobile_1 or "").strip()
        clean_alt2 = (alt_mobile_2 or "").strip()

        if len(clean_name) < 2:
            raise ValueError("Please enter your full name (minimum 2 characters).")
        if not USERNAME_RE.match(clean_user):
            raise ValueError("Username must be 3-24 characters (letters, numbers, underscore only).")
        if not EMAIL_RE.match(clean_email):
            raise ValueError("Please enter a valid email address (e.g. name@example.com).")
        if not MOBILE_10_RE.match(clean_mobile):
            raise ValueError("Primary mobile number must be exactly 10 digits.")
        if clean_alt1 and not MOBILE_10_RE.match(clean_alt1):
            raise ValueError("Alternate mobile 1 must be exactly 10 digits.")
        if clean_alt2 and not MOBILE_10_RE.match(clean_alt2):
            raise ValueError("Alternate mobile 2 must be exactly 10 digits.")
        if clean_alt1 and clean_alt1 == clean_mobile:
            raise ValueError("Alternate mobile 1 must be different from primary mobile number.")
        if clean_alt2 and (clean_alt2 == clean_mobile or (clean_alt1 and clean_alt2 == clean_alt1)):
            raise ValueError("Alternate mobile 2 must be different from other mobile numbers.")
        if len(password or "") < 6:
            raise ValueError("Password must be at least 6 characters.")

        with self._lock:
            accounts = self._load_accounts()
            for a in accounts:
                if str(a.get("username") or "").lower() == clean_user:
                    raise ValueError("This username is already taken. Please choose another.")
                if clean_email and str(a.get("email") or "").lower() == clean_email:
                    raise ValueError("This email address is already registered.")
                if clean_mobile and str(a.get("mobile") or "") == clean_mobile:
                    raise ValueError("This mobile number is already registered.")

            salt = secrets.token_hex(16)
            account: dict[str, object] = {
                "full_name": clean_name,
                "username": clean_user,
                "email": clean_email,
                "mobile": clean_mobile,
                "alt_mobile_1": clean_alt1,
                "alt_mobile_2": clean_alt2,
                "salt": salt,
                "password_hash": _hash_password(password, salt),
                "base_lang": None,
                "target_lang": None,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            accounts.append(account)
            self._save_accounts(accounts)
        return self._public_user(account)

    def login(self, identifier: str, password: str) -> dict[str, object]:
        clean_id = (identifier or "").strip().lower()
        clean_digits = _normalize_digits(clean_id)
        if not clean_id or not password:
            raise ValueError("Please enter your username/email/mobile and password.")

        with self._lock:
            accounts = self._load_accounts()
            match = None
            for a in accounts:
                u = str(a.get("username") or "").lower()
                em = str(a.get("email") or "").lower()
                mob = str(a.get("mobile") or "")
                if clean_id == u or (em and clean_id == em) or (clean_digits and len(clean_digits) == 10 and clean_digits == mob):
                    match = a
                    break

            if match is None:
                raise ValueError("Account not found. Please register first.")
            expected = str(match.get("password_hash") or "")
            salt = str(match.get("salt") or "")
            actual = _hash_password(password, salt)
            if not hmac.compare_digest(expected, actual):
                raise ValueError("Incorrect password. Please try again.")
            self._save_session(str(match.get("username") or ""))
            return self._public_user(match)

    def logout(self) -> None:
        with self._lock:
            self._save_session(None)

    def current_user(self) -> Optional[dict[str, object]]:
        with self._lock:
            active_user = self._load_session()
            if not active_user:
                return None
            accounts = self._load_accounts()
            match = next((a for a in accounts if str(a.get("username") or "").lower() == active_user), None)
            if match is None:
                self._save_session(None)
                return None
            return self._public_user(match)

    def list_public_users(self) -> list[dict[str, object]]:
        """List registered customer profiles (without password hashes/salts) for server inspection."""
        with self._lock:
            return [self._public_user(a) for a in self._load_accounts()]

    def set_language_step(self, step: str, lang_code: str) -> dict[str, object]:
        if step not in ("base", "target"):
            raise ValueError("Invalid setup step. Use 'base' or 'target'.")
        if lang_code not in LANGUAGES:
            raise ValueError(f"Unsupported language: {lang_code}")

        with self._lock:
            active_user = self._load_session()
            if not active_user:
                raise PermissionError("Please sign in first.")
            accounts = self._load_accounts()
            match = next((a for a in accounts if str(a.get("username") or "").lower() == active_user), None)
            if match is None:
                raise PermissionError("Session expired. Please sign in again.")

            if step == "base":
                match["base_lang"] = lang_code
                if match.get("target_lang") == lang_code:
                    match["target_lang"] = None
            else:
                if match.get("base_lang") == lang_code:
                    raise ValueError("Please choose a different language from your base language.")
                match["target_lang"] = lang_code

            self._save_accounts(accounts)
            return self._public_user(match)

    def has_any_account(self) -> bool:
        with self._lock:
            return len(self._load_accounts()) > 0
