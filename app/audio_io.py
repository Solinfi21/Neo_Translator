"""Microphone Push-to-Talk, continuous VAD listener, and WAV audio utilities."""

from __future__ import annotations

import io
import queue
import threading
import wave
from collections import deque
from typing import Callable, Optional

import numpy as np
import sounddevice as sd
from faster_whisper.vad import get_vad_model

from app.config import CHANNELS, SAMPLE_RATE


def wav_bytes_to_pcm_float(wav_bytes: bytes, target_rate: int = SAMPLE_RATE) -> tuple[np.ndarray, int]:
    """Decode 16-bit PCM WAV bytes and resample cleanly to mono float32 at target_rate (16kHz)."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        rate = wf.getframerate()
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if sampwidth != 2:
        raise ValueError(f"Unsupported sample width: {sampwidth * 8}-bit (expected 16-bit PCM)")
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if n_channels > 1:
        audio = audio.reshape(-1, n_channels).mean(axis=1)
    if rate != target_rate and audio.size > 0:
        new_length = max(1, int(round(audio.shape[0] * (target_rate / rate))))
        x_old = np.linspace(0.0, 1.0, num=audio.shape[0], endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=new_length, endpoint=False)
        audio = np.interp(x_new, x_old, audio).astype(np.float32)
    return audio, target_rate


def play_wav_bytes(wav_bytes: bytes) -> None:
    """Play WAV audio synchronously through the system default output device."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        rate = wf.getframerate()
        n_channels = wf.getnchannels()
        frames = wf.readframes(wf.getnframes())
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if n_channels > 1:
        audio = audio.reshape(-1, n_channels)
    sd.play(audio, samplerate=rate)
    sd.wait()


class PushToTalkRecorder:
    """Thread-safe microphone recorder simulating a hardware Push-to-Talk button."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self._lock = threading.Lock()
        self._frames: list[np.ndarray] = []
        self._stream: Optional[sd.InputStream] = None
        self._recording = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    def _callback(self, indata: np.ndarray, frames: int, time_info: object, status: object) -> None:
        if self._recording:
            with self._lock:
                self._frames.append(indata[:, 0].copy())

    def start(self) -> None:
        """Begin capturing microphone audio."""
        with self._lock:
            if self._recording:
                return
            self._frames = []
            self._recording = True
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype="float32",
                blocksize=1024,
                callback=self._callback,
            )
            self._stream.start()

    def stop(self) -> np.ndarray:
        """Stop capturing and return the recorded 16kHz mono float32 waveform."""
        with self._lock:
            self._recording = False
            stream = self._stream
            self._stream = None
        if stream is not None:
            stream.stop()
            stream.close()
        with self._lock:
            if not self._frames:
                return np.zeros(0, dtype=np.float32)
            audio = np.concatenate(self._frames, axis=0).astype(np.float32)
            self._frames = []
        return audio


class ContinuousSpeechListener:
    """Continuous hands-free microphone listener using Silero VAD for turn segmentation."""

    CHUNK_SAMPLES = 512  # 32ms at 16kHz

    def __init__(
        self,
        on_utterance: Callable[[np.ndarray], None],
        on_state: Optional[Callable[[str], None]] = None,
        sample_rate: int = SAMPLE_RATE,
    ) -> None:
        self.on_utterance = on_utterance
        self.on_state = on_state
        self.sample_rate = sample_rate
        self._raw_queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=400)
        self._stop_event = threading.Event()
        self._paused = False
        self._stream: Optional[sd.InputStream] = None
        self._worker: Optional[threading.Thread] = None

    def _audio_callback(self, indata: np.ndarray, frames: int, time_info: object, status: object) -> None:
        if self._paused or self._stop_event.is_set():
            return
        try:
            self._raw_queue.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def start(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        self._stop_event.clear()
        self._paused = False
        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=CHANNELS,
            dtype="float32",
            blocksize=self.CHUNK_SAMPLES,
            callback=self._audio_callback,
        )
        self._worker = threading.Thread(target=self._process_loop, daemon=True)
        self._worker.start()
        self._stream.start()

    def pause(self) -> None:
        """Temporarily ignore incoming mic frames (e.g., while translating or playing TTS)."""
        self._paused = True

    def resume(self) -> None:
        """Resume continuous listening after draining buffered residual frames."""
        while not self._raw_queue.empty():
            try:
                self._raw_queue.get_nowait()
            except queue.Empty:
                break
        self._paused = False

    def stop(self) -> None:
        self._stop_event.set()
        self._paused = True
        stream = self._stream
        self._stream = None
        if stream is not None:
            stream.stop()
            stream.close()
        if self._worker is not None and self._worker.is_alive():
            self._worker.join(timeout=1.5)
        self._worker = None

    def _process_loop(self) -> None:
        vad = get_vad_model()
        h = np.zeros((1, 1, 128), dtype=np.float32)
        c = np.zeros((1, 1, 128), dtype=np.float32)
        context = np.zeros((1, 64), dtype=np.float32)

        pre_roll: deque[np.ndarray] = deque(maxlen=12)  # ~384ms pre-speech buffer
        utterance: list[np.ndarray] = []
        speaking = False
        speech_streak = 0
        silence_frames = 0

        def reset_vad() -> None:
            nonlocal h, c, context, speaking, speech_streak, silence_frames, utterance
            h.fill(0.0)
            c.fill(0.0)
            context.fill(0.0)
            pre_roll.clear()
            utterance = []
            speaking = False
            speech_streak = 0
            silence_frames = 0

        while not self._stop_event.is_set():
            if self._paused:
                reset_vad()
                while not self._raw_queue.empty():
                    try:
                        self._raw_queue.get_nowait()
                    except queue.Empty:
                        break
                self._stop_event.wait(0.03)
                continue

            try:
                chunk = self._raw_queue.get(timeout=0.08)
            except queue.Empty:
                continue

            if chunk.shape[0] != self.CHUNK_SAMPLES:
                continue

            rms = float(np.sqrt(np.mean(chunk * chunk)))
            inp = np.concatenate([context, chunk.reshape(1, self.CHUNK_SAMPLES)], axis=1)
            out, h, c = vad.session.run(None, {"input": inp, "h": h, "c": c})
            context = chunk[-64:].reshape(1, 64)
            prob = float(out[0][0])

            if not speaking:
                pre_roll.append(chunk)
                if prob >= 0.45 and rms >= 0.006:
                    speech_streak += 1
                    if speech_streak >= 3:
                        speaking = True
                        utterance = list(pre_roll)
                        pre_roll.clear()
                        silence_frames = 0
                        if self.on_state:
                            self.on_state("speaking")
                else:
                    speech_streak = 0
            else:
                utterance.append(chunk)
                if prob >= 0.35 and rms >= 0.005:
                    silence_frames = 0
                else:
                    silence_frames += 1

                # Stop after ~900ms silence (28 frames) or 15s max (468 frames)
                if silence_frames >= 28 or len(utterance) >= 468:
                    if len(utterance) >= 14:  # >= 448ms valid utterance
                        audio = np.concatenate(utterance, axis=0).astype(np.float32)
                        self.pause()
                        reset_vad()
                        self.on_utterance(audio)
                    else:
                        reset_vad()
                        if self.on_state:
                            self.on_state("listening")
