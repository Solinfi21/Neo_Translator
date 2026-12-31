"""FastAPI + WebSocket server powering the Pocket Handheld Simulator UI."""

from __future__ import annotations

import asyncio
import base64
import os
import threading
import webbrowser
from contextlib import asynccontextmanager
from typing import Optional

# Lock Hugging Face into strict offline mode for Whisper & NLLB runtime
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.audio_io import ContinuousSpeechListener, PushToTalkRecorder, wav_bytes_to_pcm_float
from app.auth import AuthService
from app.config import LANGUAGES, STATIC_DIR, list_voice_options
from app.history import OcrHistoryStore
from app.language_manager import LanguagePackManager
from app.ocr import OfflineOCR
from app.phrasebook import TourismPhrasebook
from app.pipeline import TranslatorEngine, get_process_ram_mb
from app.tools import load_currency_rates, refresh_currency_rates


class StopPttRequest(BaseModel):
    src_lang: str
    tgt_lang: Optional[str] = None
    speed: Optional[float] = Field(default=None, ge=0.25, le=2.0)
    voice_profile: Optional[str] = None


class TextTranslateRequest(BaseModel):
    text: str
    src_lang: str
    tgt_lang: Optional[str] = None
    speed: Optional[float] = Field(default=None, ge=0.25, le=2.0)
    voice_profile: Optional[str] = None


class SpeakRequest(BaseModel):
    text: str
    lang: str
    speed: Optional[float] = Field(default=None, ge=0.25, le=2.0)
    voice_profile: Optional[str] = None


class SetSpeedRequest(BaseModel):
    speed: float = Field(ge=0.25, le=2.0)


class SetVoiceRequest(BaseModel):
    lang: str
    voice_profile: str


class LanguagePackRequest(BaseModel):
    code: str


class OcrTranslateRequest(BaseModel):
    image_b64: str
    src_lang: str
    tgt_lang: Optional[str] = None
    speed: Optional[float] = Field(default=None, ge=0.25, le=2.0)
    voice_profile: Optional[str] = None
    camera_profile: str = Field(default="8mp")
    save_history: bool = Field(default=True)


class RegisterRequest(BaseModel):
    full_name: str
    username: str
    email: str
    mobile: str
    alt_mobile_1: str = ""
    alt_mobile_2: str = ""
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class SetupLanguageRequest(BaseModel):
    step: str
    code: str


_engine: Optional[TranslatorEngine] = None
_engine_error: Optional[str] = None
_recorder = PushToTalkRecorder()
_phrasebook = TourismPhrasebook()
_pack_manager = LanguagePackManager()
_ocr_status_probe = OfflineOCR()
_ocr_history = OcrHistoryStore()
_auth = AuthService()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _engine, _engine_error
    try:
        _engine = TranslatorEngine()
        _engine_error = None
    except Exception as exc:
        _engine = None
        _engine_error = str(exc)
    if os.environ.get("TRANSLATOR_OPEN_BROWSER") == "1" and _engine is not None:
        threading.Timer(0.8, webbrowser.open, args=["http://127.0.0.1:8000"]).start()
    yield


app = FastAPI(title="Neo Translator", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _require_engine() -> TranslatorEngine:
    if _engine is None:
        raise HTTPException(
            status_code=503,
            detail=_engine_error or "Translator models are not loaded. Run scripts/setup_models.py first.",
        )
    return _engine


def _validate_code(code: str) -> None:
    if code not in LANGUAGES:
        raise HTTPException(status_code=400, detail=f"Unsupported language: {code}")


def _catalog_with_voices() -> list[dict[str, object]]:
    items = _pack_manager.list_catalog()
    for item in items:
        item["voice_options"] = list_voice_options(str(item["code"]))
    return items


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def status() -> dict[str, object]:
    catalog = _catalog_with_voices()
    installed = {item["code"]: item for item in catalog if item["installed"]}
    return {
        "ready": _engine is not None,
        "error": _engine_error,
        "voice_speed": _engine.voice_speed if _engine is not None else 1.0,
        "voice_profiles": _engine.voice_profiles if _engine is not None else {},
        "languages": installed,
        "catalog": catalog,
        "ram_mb": round(get_process_ram_mb(), 1),
        "recording": _recorder.is_recording,
        "ocr": (_engine.ocr.status() if _engine is not None else _ocr_status_probe.status()),
        "user": _auth.current_user(),
    }


@app.get("/api/auth/me")
def auth_me() -> dict[str, object]:
    return {"user": _auth.current_user(), "has_accounts": _auth.has_any_account()}


@app.post("/api/auth/register")
def auth_register(req: RegisterRequest) -> dict[str, object]:
    try:
        user = _auth.register(
            full_name=req.full_name,
            username=req.username,
            email=req.email,
            mobile=req.mobile,
            alt_mobile_1=req.alt_mobile_1,
            alt_mobile_2=req.alt_mobile_2,
            password=req.password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"user": user, "message": "Account created successfully! Please sign in."}


@app.get("/api/auth/users")
def auth_list_users() -> dict[str, object]:
    users = _auth.list_public_users()
    return {"count": len(users), "users": users}


@app.post("/api/auth/login")
def auth_login(req: LoginRequest) -> dict[str, object]:
    try:
        user = _auth.login(req.username, req.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"user": user}


@app.post("/api/auth/logout")
def auth_logout() -> dict[str, object]:
    _auth.logout()
    return {"ok": True}


@app.post("/api/auth/setup_language")
def auth_setup_language(req: SetupLanguageRequest) -> dict[str, object]:
    _validate_code(req.code)
    try:
        # Install the chosen language pack first if not already present
        installed_item = _pack_manager.install(req.code)
        user = _auth.set_language_step(req.step, req.code)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    catalog = _catalog_with_voices()
    installed = {c["code"]: c for c in catalog if c["installed"]}
    return {
        "user": user,
        "language": installed_item,
        "installed": installed,
        "catalog": catalog,
    }


@app.get("/api/ocr/status")
def ocr_status() -> dict[str, object]:
    ocr = _engine.ocr if _engine is not None else _ocr_status_probe
    return ocr.status()


@app.get("/api/tools/rates")
def tools_rates() -> dict[str, object]:
    return load_currency_rates()


@app.post("/api/tools/rates/refresh")
def tools_rates_refresh() -> dict[str, object]:
    try:
        return refresh_currency_rates()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"ऑनलाइन रेट अपडेट नहीं हो सके (ऑफलाइन रेट सक्रिय हैं): {exc}",
        ) from exc


@app.post("/api/ocr_translate")
def ocr_translate(req: OcrTranslateRequest) -> dict[str, object]:
    engine = _require_engine()
    _validate_code(req.src_lang)
    if req.tgt_lang:
        _validate_code(req.tgt_lang)

    raw_b64 = req.image_b64.strip()
    if "," in raw_b64 and raw_b64.lower().startswith("data:image/"):
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        image_bytes = base64.b64decode(raw_b64, validate=False)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"अमान्य Base64 इमेज डेटा: {exc}") from exc

    try:
        result, ocr_res, _wav = engine.translate_image(
            image_bytes,
            req.src_lang,
            tgt_lang=req.tgt_lang,
            speed=req.speed,
            voice_profile=req.voice_profile,
            camera_profile=req.camera_profile,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    payload = result.to_dict()
    payload["ocr"] = ocr_res.to_dict()
    if req.save_history and result.source_text:
        saved_entry = _ocr_history.add_entry(
            image_bytes=image_bytes,
            src_lang=result.src_lang,
            tgt_lang=result.tgt_lang,
            source_text=result.source_text,
            translated_text=result.translated_text,
            orig_width=ocr_res.orig_width,
            orig_height=ocr_res.orig_height,
            orig_mp=ocr_res.orig_mp,
            backend=ocr_res.backend,
        )
        payload["history_entry"] = saved_entry
    return payload


@app.get("/api/ocr/history")
def ocr_history_list(limit: int = 50) -> dict[str, object]:
    return {"entries": _ocr_history.list_entries(limit=limit)}


@app.get("/api/ocr/history/{entry_id}/thumb")
def ocr_history_thumb(entry_id: str) -> FileResponse:
    path = _ocr_history.get_thumbnail_path(entry_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(path, media_type="image/jpeg")


@app.delete("/api/ocr/history/{entry_id}")
def ocr_history_delete(entry_id: str) -> dict[str, object]:
    deleted = _ocr_history.delete_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="History entry not found")
    return {"deleted": True, "id": entry_id}


@app.post("/api/ocr/history/clear")
def ocr_history_clear() -> dict[str, object]:
    removed = _ocr_history.clear_all()
    return {"cleared": True, "removed": removed}


@app.get("/api/languages")
def list_languages() -> dict[str, object]:
    catalog = _catalog_with_voices()
    installed = {item["code"]: item for item in catalog if item["installed"]}
    return {"installed": installed, "catalog": catalog}


@app.post("/api/languages/install")
def install_language(req: LanguagePackRequest) -> dict[str, object]:
    _validate_code(req.code)
    try:
        item = _pack_manager.install(req.code)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    catalog = _catalog_with_voices()
    installed = {c["code"]: c for c in catalog if c["installed"]}
    return {"language": item, "installed": installed, "catalog": catalog}


@app.post("/api/languages/uninstall")
def uninstall_language(req: LanguagePackRequest) -> dict[str, object]:
    _validate_code(req.code)
    tts = _engine.tts if _engine is not None else None
    try:
        item = _pack_manager.uninstall(req.code, tts=tts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    catalog = _catalog_with_voices()
    installed = {c["code"]: c for c in catalog if c["installed"]}
    return {"language": item, "installed": installed, "catalog": catalog}


@app.post("/api/set_speed")
def set_speed(req: SetSpeedRequest) -> dict[str, object]:
    engine = _require_engine()
    active_speed = engine.set_voice_speed(req.speed)
    return {"voice_speed": active_speed}


@app.post("/api/set_voice")
def set_voice(req: SetVoiceRequest) -> dict[str, object]:
    engine = _require_engine()
    _validate_code(req.lang)
    try:
        active = engine.set_voice_profile(req.lang, req.voice_profile)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"lang": req.lang, "voice_profile": active, "voice_profiles": engine.voice_profiles}


@app.get("/api/phrasebook")
def phrasebook(lang: Optional[str] = None) -> dict[str, object]:
    if lang:
        _validate_code(lang)
        engine = _require_engine()
        return {"lang": lang, "entries": engine.get_phrases_for_lang(lang)}
    return {"entries": _phrasebook.list_by_category()}


@app.post("/api/speak")
def speak(req: SpeakRequest) -> dict[str, object]:
    engine = _require_engine()
    _validate_code(req.lang)
    try:
        wav_bytes, tts_ms = engine.speak_text(
            req.text,
            req.lang,
            speed=req.speed,
            voice_profile=req.voice_profile,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "lang": req.lang,
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "tts_ms": round(tts_ms, 1),
    }


@app.post("/api/ptt/start")
def ptt_start() -> dict[str, object]:
    _require_engine()
    try:
        _recorder.start()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Microphone unavailable: {exc}") from exc
    return {"recording": True}


@app.post("/api/ptt/stop")
def ptt_stop(req: StopPttRequest) -> dict[str, object]:
    engine = _require_engine()
    _validate_code(req.src_lang)
    if req.tgt_lang:
        _validate_code(req.tgt_lang)
    audio = _recorder.stop()
    try:
        result, _wav = engine.translate_audio(
            audio, req.src_lang, tgt_lang=req.tgt_lang, speed=req.speed, voice_profile=req.voice_profile
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.to_dict()


@app.post("/api/translate_text")
def translate_text(req: TextTranslateRequest) -> dict[str, object]:
    engine = _require_engine()
    _validate_code(req.src_lang)
    if req.tgt_lang:
        _validate_code(req.tgt_lang)
    try:
        result, _wav = engine.translate_text(
            req.text, req.src_lang, tgt_lang=req.tgt_lang, speed=req.speed, voice_profile=req.voice_profile
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.to_dict()


@app.post("/api/translate_wav")
async def translate_wav(
    src_lang: str,
    request: Request,
    tgt_lang: Optional[str] = None,
) -> dict[str, object]:
    engine = _require_engine()
    _validate_code(src_lang)
    if tgt_lang:
        _validate_code(tgt_lang)
    wav_bytes = await request.body()
    audio, _rate = wav_bytes_to_pcm_float(wav_bytes)
    try:
        result, _wav = engine.translate_audio(audio, src_lang, tgt_lang=tgt_lang)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.to_dict()


@app.websocket("/ws/listen")
async def ws_listen(websocket: WebSocket) -> None:
    await websocket.accept()
    if _engine is None:
        await websocket.send_json({"type": "error", "message": "Models not loaded yet."})
        await websocket.close()
        return

    engine = _engine
    loop = asyncio.get_running_loop()
    out_queue: asyncio.Queue[dict[str, object]] = asyncio.Queue()
    state_lock = threading.Lock()
    cfg: dict[str, object] = {
        "lang_a": "hi",
        "lang_b": "en",
        "speed": engine.voice_speed,
        "voice_profiles": dict(engine.voice_profiles),
    }
    listener: Optional[ContinuousSpeechListener] = None

    def push_msg(payload: dict[str, object]) -> None:
        loop.call_soon_threadsafe(out_queue.put_nowait, payload)

    def handle_state(st: str) -> None:
        push_msg({"type": "state", "state": st})

    def handle_utterance(audio) -> None:
        active_listener = listener
        push_msg({"type": "state", "state": "translating"})
        with state_lock:
            la = str(cfg["lang_a"])
            lb = str(cfg["lang_b"])
            spd = float(cfg["speed"])
            vprofs = dict(cfg["voice_profiles"])  # type: ignore[arg-type]
        try:
            res, _wav = engine.translate_auto_audio(audio, la, lb, speed=spd, voice_profiles=vprofs)
            if res.source_text:
                payload = res.to_dict()
                payload["type"] = "result"
                push_msg(payload)
                return
        except Exception as exc:
            push_msg({"type": "error", "message": str(exc)})
        if active_listener is not None and active_listener is listener:
            active_listener.resume()
            push_msg({"type": "state", "state": "listening"})

    async def sender_loop() -> None:
        while True:
            msg = await out_queue.get()
            await websocket.send_json(msg)

    sender_task = asyncio.create_task(sender_loop())
    try:
        while True:
            msg = await websocket.receive_json()
            action = msg.get("action")
            if action == "start":
                if _recorder.is_recording:
                    _recorder.stop()
                with state_lock:
                    cfg["lang_a"] = str(msg.get("lang_a", cfg["lang_a"]))
                    cfg["lang_b"] = str(msg.get("lang_b", cfg["lang_b"]))
                    cfg["speed"] = float(msg.get("speed", cfg["speed"]))
                    if isinstance(msg.get("voice_profiles"), dict):
                        cfg["voice_profiles"] = dict(msg["voice_profiles"])
                if listener is None:
                    listener = ContinuousSpeechListener(on_utterance=handle_utterance, on_state=handle_state)
                    listener.start()
                else:
                    listener.resume()
                await websocket.send_json({"type": "state", "state": "listening"})
            elif action == "update":
                with state_lock:
                    if "lang_a" in msg:
                        cfg["lang_a"] = str(msg["lang_a"])
                    if "lang_b" in msg:
                        cfg["lang_b"] = str(msg["lang_b"])
                    if "speed" in msg:
                        cfg["speed"] = float(msg["speed"])
                    if isinstance(msg.get("voice_profiles"), dict):
                        cfg["voice_profiles"] = dict(msg["voice_profiles"])
            elif action == "resume":
                await asyncio.sleep(0.35)
                if listener is not None:
                    listener.resume()
                    await websocket.send_json({"type": "state", "state": "listening"})
            elif action == "stop":
                if listener is not None:
                    listener.stop()
                    listener = None
                await websocket.send_json({"type": "state", "state": "stopped"})
    except WebSocketDisconnect:
        pass
    finally:
        if listener is not None:
            listener.stop()
        sender_task.cancel()
