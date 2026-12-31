"""Offline travel utilities: currency rates cache and unit/currency helpers."""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from app.config import DATA_DIR

RATES_CACHE_PATH: Path = DATA_DIR / "currency_rates.json"

# Built-in offline reference rates (base: 1 USD) so conversion works with zero internet.
DEFAULT_RATES_USD: dict[str, float] = {
    "USD": 1.0,
    "INR": 84.50,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 154.0,
    "AED": 3.67,
    "THB": 34.5,
    "SGD": 1.34,
    "CAD": 1.40,
    "AUD": 1.54,
    "CHF": 0.88,
    "CNY": 7.24,
    "SAR": 3.75,
    "KRW": 1395.0,
}

CURRENCY_LABELS: dict[str, str] = {
    "INR": "INR — भारतीय रुपया (₹)",
    "USD": "USD — अमेरिकी डॉलर ($)",
    "EUR": "EUR — यूरो (€)",
    "GBP": "GBP — ब्रिटिश पाउंड (£)",
    "JPY": "JPY — जापानी येन (¥)",
    "AED": "AED — यूएई दिरहम",
    "THB": "THB — थाई बहत (฿)",
    "SGD": "SGD — सिंगापुर डॉलर",
    "CAD": "CAD — कनाडाई डॉलर",
    "AUD": "AUD — ऑस्ट्रेलियाई डॉलर",
    "CHF": "CHF — स्विस फ़्रैंक",
    "CNY": "CNY — चीनी युआन",
    "SAR": "SAR — सऊदी रियाल",
    "KRW": "KRW — कोरियन वॉन (₩)",
}


def load_currency_rates() -> dict[str, object]:
    """Load cached offline currency rates if available, otherwise built-in defaults."""
    if RATES_CACHE_PATH.exists():
        try:
            data = json.loads(RATES_CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("rates"), dict):
                merged = dict(DEFAULT_RATES_USD)
                for code, val in data["rates"].items():
                    if code in DEFAULT_RATES_USD:
                        try:
                            num = float(val)
                            if num > 0:
                                merged[code] = num
                        except (TypeError, ValueError):
                            pass
                return {
                    "base": "USD",
                    "rates": merged,
                    "labels": CURRENCY_LABELS,
                    "updated_at": str(data.get("updated_at") or "offline-default"),
                    "source": str(data.get("source") or "cache"),
                }
        except Exception:
            pass

    return {
        "base": "USD",
        "rates": dict(DEFAULT_RATES_USD),
        "labels": CURRENCY_LABELS,
        "updated_at": "ऑफलाइन डिफ़ॉल्ट रेट",
        "source": "builtin",
    }


def refresh_currency_rates(timeout: float = 8.0) -> dict[str, object]:
    """Optionally fetch latest exchange rates when user clicks Refresh (requires internet)."""
    url = "https://open.er-api.com/v6/latest/USD"
    req = urllib.request.Request(url, headers={"User-Agent": "OfflinePocketTranslator/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    raw_rates = payload.get("rates")
    if not isinstance(raw_rates, dict):
        raise ValueError("Invalid exchange rate response.")

    filtered: dict[str, float] = {}
    for code, default_val in DEFAULT_RATES_USD.items():
        val = raw_rates.get(code, default_val)
        try:
            num = float(val)
            filtered[code] = num if num > 0 else default_val
        except (TypeError, ValueError):
            filtered[code] = default_val

    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    record = {
        "base": "USD",
        "rates": filtered,
        "updated_at": updated_at,
        "source": "online-cached",
    }
    RATES_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    RATES_CACHE_PATH.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        **record,
        "labels": CURRENCY_LABELS,
    }


def convert_currency(amount: float, from_code: str, to_code: str, rates: dict[str, float] | None = None) -> float:
    """Convert amount between two currencies using USD-based rate table."""
    active_rates = rates or dict(DEFAULT_RATES_USD)
    src = from_code.upper()
    dst = to_code.upper()
    if src not in active_rates or dst not in active_rates:
        raise ValueError(f"Unsupported currency pair: {src} -> {dst}")
    usd_amount = amount / active_rates[src]
    return usd_amount * active_rates[dst]
