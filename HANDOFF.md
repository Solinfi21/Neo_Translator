# Neo Translator — Session Handoff

- **Last Updated:** 2026-12-31 23:12
- **Machine:** Windows PC
- **Workspace Folder:** `F:\Kaam\Project\Neo_Translator` (renamed from `Language`)
- **GitHub Status:** Both `Solinfi21/Neo_Translator` and old `Solinfi21/Language` are **not present / deleted** on GitHub. Ready for a clean fresh repo setup (`Solinfi21/Neo_Translator`).

## Current Goal
1. Reset local `.git` and push a completely clean fresh `Solinfi21/Neo_Translator` repository (code + handoff + chat history) to GitHub for smooth two-PC sync.
2. Continue finalizing all product features in the **PC Desktop App (`FastAPI + Web UI`)** before porting updates to `mobile_app/` (Android Flutter).

## All Key Decisions From Previous Chat
- **Talk in Hindi** with the user.
- **Target App:** Make **ALL modifications only in the PC Desktop App** (`app/` + `static/`) until the full product is finalized. Do **NOT** modify `mobile_app/` yet.
- **Do not ask unnecessary permission prompts** — implement requested modifications directly and verify them.
- **App Name:** Renamed to **`Neo Translator`** everywhere (`<title>`, auth screen, FastAPI title, `start_app.bat`).
- **Zero Pre-Installed Languages:** Hindi (`hi`) and English (`en`) are **NOT** pre-installed (`core: False` for all 14 languages). Users choose their own **Base Language** first (e.g., Tamil), then **Communication/Target Language** (e.g., Hindi/English/Spanish) on first login.
- **Reserved / Deferred Features (keep for later hardware/commercial phase):**
  - 4G physical SIM slot
  - Built-in eSIM
  - Lifetime free data bundle
  - Formal HIPAA / GDPR certification & encryption stack
- **`Registration_Module` note:** User has a separate universal licensing module at `F:\Kaam\Project\Registration_Module` (`vyomweb`, with `admin-key-generator.html` & `generate-key.js`). It is **not yet integrated** into `Neo_Translator`.

## Completed Features in `F:\Kaam\Project\Neo_Translator`
- **English Login + Registration + 2-Step Language Setup (`app/auth.py`, `app/server.py`, `static/`):**
  - Default English `Sign In` / `Register` screen opens first; bottom hardware buttons (`[H]` / `[L]`) stay hidden until login & 2-step setup finish.
  - Separate validated registration fields: Full Name, Username (3–24 chars), Email ID (regex), Primary Mobile (exact 10 digits), Alternate Mobile 1 & 2 (optional, exact 10 digits, unique), Password (min 6 chars) + Confirm Password.
  - Login supports Username, Email ID, or 10-digit Mobile; salted SHA-256 hashes stored in `data/accounts.json` (in `.gitignore`).
  - Admin inspection endpoint: `GET /api/auth/users` (strips password hashes & salts).
- **5–8 MP Camera OCR (`app/ocr.py`, `app/config.py`, `app/pipeline.py`, `app/server.py`, `static/`):**
  - `5mp` (`2560×1920`) and `8mp` (`3264×2448`) profiles, EXIF fix, smart resize (max `2048px`), grayscale/autocontrast/sharpening, `TESSERACT_LANG_CODES` for all 14 languages.
  - **`कैमरा`** tab (`[C]`) with live webcam capture & photo upload, `GET /api/ocr/status`, `POST /api/ocr_translate`.
  - **Tesseract OCR installed on this PC:** `tesseract v5.5.3` (`C:\Program Files\Tesseract-OCR\tesseract.exe`) + `pytesseract>=0.3.13` (`eng` + `osd`; `rapidocr-onnxruntime` has no Python 3.15 wheel).
- **Photo History (`app/history.py`, `app/server.py`, `static/`):**
  - Local `data/ocr_history.json` + JPEG thumbnails in `data/ocr_history_thumbs/` (ignored in `.gitignore`, max 50 items, Save ON/OFF toggle, `🔊` play, delete, Clear All).
- **Travel Tools (`app/tools.py`, `app/server.py`, `static/`):**
  - **`टूल्स`** tab (`[T]`) with offline **World Clock**, **Currency Converter** (14 currencies + optional refresh), and **Unit Conversion**.
- **CLI Cleanup (`app/cli.py`, `app/translator.py`):**
  - Fixed `KeyError: 'hi'` for zero installed languages; added `[i] Install language pack`.
  - Suppressed noisy `[transformers]` PyTorch & `fix_mistral_regex` warnings.
- **Environment Setup (This PC):**
  - Python 3.12.10 installed via Chocolatey; `.venv` created and `requirements.txt` installed.
  - Offline AI models downloaded (`Whisper small` + `NLLB-200 INT8`); pre-installed `hi`/`en` Piper packs removed so 0 languages are pre-installed.

## Ignored Runtime / Secret Files (`.gitignore`)
- `.venv/`, `models/`, `data/accounts.json`, `data/session.json`, `data/currency_rates.json`, `data/ocr_history.json`, `data/ocr_history_thumbs/`, `.env`, `Master Key.txt`, `*.apk`, `*.zip`.

## Next Steps (Start Here in New Chat)
1. Confirm `F:\Kaam\Project\Neo_Translator` is open as the active workspace.
2. Remove old `.git` if needed (or re-init cleanly), create fresh GitHub repo `Solinfi21/Neo_Translator`, commit & push clean code + `HANDOFF.md` + `.chat-history/`.
3. Optional: recreate `.venv` if `pip.exe` wrappers still reference the old `Language` path (`start_app.bat` already works via relative `.venv\Scripts\python.exe`).
4. Continue adding/refining remaining **PC app** features; port to `mobile_app/` only after PC app is finalized.
