"""Live HTTP smoke test for the FastAPI Handheld Simulator server."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PORT = 8012
BASE_URL = f"http://127.0.0.1:{PORT}"


def _get(path: str) -> tuple[int, dict | str]:
    with urllib.request.urlopen(f"{BASE_URL}{path}", timeout=30) as resp:
        body = resp.read().decode("utf-8")
        ctype = resp.headers.get("Content-Type", "")
        if "application/json" in ctype:
            return resp.status, json.loads(body)
        return resp.status, body


def _post_json(path: str, payload: dict) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def _post_bytes(path: str, raw_bytes: bytes) -> tuple[int, dict]:
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=raw_bytes,
        headers={"Content-Type": "audio/wav"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def main() -> None:
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.server:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
        ],
        cwd=str(ROOT_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        ready = False
        for _ in range(90):
            if proc.poll() is not None:
                out = proc.stdout.read() if proc.stdout else ""
                raise RuntimeError(f"Server exited early:\n{out}")
            try:
                code, st = _get("/api/status")
                if code == 200 and isinstance(st, dict) and st.get("ready"):
                    ready = True
                    print("[PASS] /api/status:", st["languages"].keys(), "catalog_count=", len(st["catalog"]))
                    break
            except Exception:
                pass
            time.sleep(0.5)
        assert ready, "Server did not become ready within 45s"

        code, html = _get("/")
        assert code == 200 and isinstance(html, str) and "Neo Translator" in html
        assert 'class="settings-section-title">Add<' in html
        assert 'id="authOverlay"' in html and 'id="setupWizardOverlay"' in html
        print("[PASS] GET / returned Neo Translator UI with Auth, Setup Wizard & Settings -> Add")

        code, auth_me = _get("/api/auth/me")
        assert code == 200 and "has_accounts" in auth_me
        code, auth_users = _get("/api/auth/users")
        assert code == 200 and "users" in auth_users
        code, ocr_st = _get("/api/ocr/status")
        assert code == 200 and "available" in ocr_st
        code, rates_st = _get("/api/tools/rates")
        assert code == 200 and "rates" in rates_st and "INR" in rates_st["rates"]
        print("[PASS] Auth, OCR status, and Travel Tools endpoints verified")

        code, langs_res = _get("/api/languages")
        assert code == 200 and len(langs_res["catalog"]) == 14
        assert all(not item["core"] for item in langs_res["catalog"])
        assert "es" not in langs_res["installed"]
        print("[PASS] /api/languages verified (14 catalog items, 0 core locks)")

        code, pb = _get("/api/phrasebook?lang=en")
        assert code == 200 and isinstance(pb, dict) and len(pb["entries"]) >= 10
        assert pb["entries"][0]["text"]
        print(f"[PASS] GET /api/phrasebook?lang=en ({len(pb['entries'])} Vakya entries)")

        # Voice speed & voice profile config endpoints
        code, sp = _post_json("/api/set_speed", {"speed": 0.25})
        assert code == 200 and sp["voice_speed"] == 0.25
        code, sv = _post_json("/api/set_voice", {"lang": "en", "voice_profile": "male_1"})
        assert code == 200 and sv["voice_profile"] == "male_1"
        code, sp_reset = _post_json("/api/set_speed", {"speed": 1.0})
        assert code == 200 and sp_reset["voice_speed"] == 1.0
        print("[PASS] POST /api/set_speed & POST /api/set_voice verified")

        # Install / uninstall cycle via API for zero-download pack ('pa')
        code, inst = _post_json("/api/languages/install", {"code": "pa"})
        assert code == 200 and "pa" in inst["installed"]
        code, uninst = _post_json("/api/languages/uninstall", {"code": "pa"})
        assert code == 200 and "pa" not in uninst["installed"]
        print("[PASS] Settings Add/Install/Uninstall API ('pa') verified")

        installed_now = langs_res["installed"]
        if "hi" in installed_now and "en" in installed_now:
            for pid in ("female_1", "female_2", "male_1", "male_2"):
                code, sv = _post_json("/api/set_voice", {"lang": "en", "voice_profile": pid})
                assert code == 200 and sv["voice_profile"] == pid
            code, spk = _post_json("/api/speak", {"text": "Hello, how can I help?", "lang": "en", "voice_profile": "male_1"})
            assert code == 200 and len(base64.b64decode(spk["audio_wav_b64"])) > 1000
            print("[PASS] POST /api/speak (4 voice profiles) verified")

            code, res = _post_json(
                "/api/translate_text",
                {"text": "बहुत बहुत धन्यवाद।", "src_lang": "hi", "tgt_lang": "en"},
            )
            assert code == 200 and res["route"] == "Phrasebook (0ms)"
            assert "thank" in res["translated_text"].lower()
            print("[PASS] Phrasebook fast-path:", res["translated_text"], f"({res['total_ms']}ms)")

            code, nmt_res = _post_json(
                "/api/translate_text",
                {"text": "मुझे हवाई अड्डे के लिए एक बड़ी टैक्सी चाहिए।", "src_lang": "hi", "tgt_lang": "en"},
            )
            assert code == 200 and nmt_res["route"] == "NLLB-200 INT8"
            wav_bytes = base64.b64decode(nmt_res["audio_wav_b64"])
            assert len(wav_bytes) > 1000
            print("[PASS] NLLB-200 HI->EN:", nmt_res["translated_text"], f"({nmt_res['total_ms']}ms)")

            code, slow_res = _post_json(
                "/api/translate_text",
                {"text": "बहुत बहुत धन्यवाद।", "src_lang": "hi", "tgt_lang": "en", "speed": 0.25},
            )
            code, fast_res = _post_json(
                "/api/translate_text",
                {"text": "बहुत बहुत धन्यवाद।", "src_lang": "hi", "tgt_lang": "en", "speed": 2.0},
            )
            assert len(base64.b64decode(slow_res["audio_wav_b64"])) > len(base64.b64decode(fast_res["audio_wav_b64"]))
            print("[PASS] Voice speed 0.25x vs 2.0x verified")

            code, wav_res = _post_bytes("/api/translate_wav?src_lang=en&tgt_lang=hi", wav_bytes)
            assert code == 200 and wav_res["source_text"]
            print(
                "[PASS] POST /api/translate_wav (EN->HI):",
                f"ASR='{wav_res['source_text']}' => '{wav_res['translated_text']}'",
            )
        else:
            code, spk_err = _post_json("/api/speak", {"text": "Hello", "lang": "en"})
            assert code == 400
            print("[PASS] Uninstalled-pack guard on /api/speak verified (zero pre-installed packs active)")

        # Verify /ws/listen WebSocket start/update/stop handshake
        import asyncio
        import websockets

        async def _check_ws() -> None:
            async with websockets.connect(f"ws://127.0.0.1:{PORT}/ws/listen") as ws:
                await ws.send(json.dumps({"action": "start", "lang_a": "hi", "lang_b": "en", "speed": 1.0}))
                msg1 = json.loads(await ws.recv())
                assert msg1 == {"type": "state", "state": "listening"}, f"Unexpected: {msg1}"
                await ws.send(json.dumps({"action": "update", "speed": 1.25}))
                await ws.send(json.dumps({"action": "stop"}))
                msg2 = json.loads(await ws.recv())
                assert msg2 == {"type": "state", "state": "stopped"}, f"Unexpected: {msg2}"

        asyncio.run(_check_ws())
        print("[PASS] WebSocket /ws/listen start/update/stop verified")

        print("\nALL HTTP SERVER SMOKE TESTS PASSED!")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
