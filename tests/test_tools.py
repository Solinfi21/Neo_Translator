"""Unit tests for offline travel tools (currency rates & conversion)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.tools import DEFAULT_RATES_USD, convert_currency, load_currency_rates


def main() -> None:
    data = load_currency_rates()
    assert data["base"] == "USD"
    assert "INR" in data["rates"] and "EUR" in data["rates"] and "JPY" in data["rates"]

    # Round-trip currency math check
    inr = convert_currency(100.0, "USD", "INR", rates=DEFAULT_RATES_USD)
    back_usd = convert_currency(inr, "INR", "USD", rates=DEFAULT_RATES_USD)
    assert abs(back_usd - 100.0) < 1e-6

    print(f"[PASS] Offline currency conversion: 100 USD = {inr:.2f} INR (roundtrip={back_usd:.2f} USD)")
    print("ALL TOOLS UNIT TESTS PASSED!")


if __name__ == "__main__":
    main()
