"""Unit tests for Neo Translator AuthService & strict registration validations."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.auth import AuthService


def _expect_error(fn, label: str) -> None:
    try:
        fn()
    except ValueError:
        return
    raise AssertionError(f"Expected ValueError for: {label}")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        auth = AuthService(
            accounts_path=tmp_path / "accounts.json",
            session_path=tmp_path / "session.json",
        )

        # Invalid username / email / mobile / alternate mobiles / password
        _expect_error(
            lambda: auth.register("Rahul", "ab", "secret12", email="rahul@example.com", mobile="9876543210"),
            "short username",
        )
        _expect_error(
            lambda: auth.register("Rahul", "rahul_1", "secret12", email="invalid-email", mobile="9876543210"),
            "invalid email",
        )
        _expect_error(
            lambda: auth.register("Rahul", "rahul_1", "secret12", email="rahul@example.com", mobile="98765"),
            "short mobile",
        )
        _expect_error(
            lambda: auth.register(
                "Rahul", "rahul_1", "secret12", email="rahul@example.com", mobile="9876543210", alt_mobile_1="12345"
            ),
            "invalid alt_mobile_1",
        )
        _expect_error(
            lambda: auth.register(
                "Rahul",
                "rahul_1",
                "secret12",
                email="rahul@example.com",
                mobile="9876543210",
                alt_mobile_1="9876543210",
            ),
            "alt_mobile_1 same as primary",
        )
        _expect_error(
            lambda: auth.register(
                "Rahul",
                "rahul_1",
                "secret12",
                email="rahul@example.com",
                mobile="9876543210",
                alt_mobile_1="9123456789",
                alt_mobile_2="9123456789",
            ),
            "alt_mobile_2 same as alt_mobile_1",
        )
        _expect_error(
            lambda: auth.register("Rahul", "rahul_1", "123", email="rahul@example.com", mobile="9876543210"),
            "short password",
        )

        # Valid registration with 2 alternate emergency mobile numbers
        u = auth.register(
            full_name="Rahul Sharma",
            username="rahul_1",
            email="rahul@example.com",
            mobile="9876543210",
            alt_mobile_1="9123456789",
            alt_mobile_2="9000011111",
            password="secret12",
        )
        assert u["username"] == "rahul_1"
        assert u["email"] == "rahul@example.com"
        assert u["mobile"] == "9876543210"
        assert u["alt_mobile_1"] == "9123456789"
        assert u["alt_mobile_2"] == "9000011111"
        assert u["needs_language_setup"] is True and u["setup_step"] == 1

        # Duplicate username / email / mobile checks
        _expect_error(
            lambda: auth.register("Other", "rahul_1", "secret12", email="other@example.com", mobile="8888888888"),
            "duplicate username",
        )
        _expect_error(
            lambda: auth.register("Other", "other_1", "secret12", email="rahul@example.com", mobile="8888888888"),
            "duplicate email",
        )
        _expect_error(
            lambda: auth.register("Other", "other_1", "secret12", email="other@example.com", mobile="9876543210"),
            "duplicate mobile",
        )

        # Login with username, email, and 10-digit mobile
        for ident in ("rahul_1", "rahul@example.com", "9876543210"):
            logged = auth.login(ident, "secret12")
            assert logged["username"] == "rahul_1"
            auth.logout()

        # Public users list omits sensitive fields
        pub = auth.list_public_users()
        assert len(pub) == 1
        assert "password_hash" not in pub[0] and "salt" not in pub[0]

        # 2-step setup
        auth.login("rahul_1", "secret12")
        s1 = auth.set_language_step("base", "hi")
        assert s1["setup_step"] == 2
        s2 = auth.set_language_step("target", "en")
        assert s2["needs_language_setup"] is False and s2["setup_step"] == 0

    print("ALL NEO TRANSLATOR AUTH & VALIDATION TESTS PASSED!")


if __name__ == "__main__":
    main()
