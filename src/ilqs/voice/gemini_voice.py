"""Speech-to-text and text-to-speech through the Gemini REST API (no SDK needed).

``transcribe`` sends one recorded clip and asks for a verbatim transcript.
``speak`` returns 16-bit mono PCM (24 kHz) from the TTS model.
Both run through ``KeyPool``, so a rate-limited key hands over to the next one.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

import httpx

from ilqs.core.settings import Settings
from ilqs.llm.keypool import KeyPool

API = "https://generativelanguage.googleapis.com/v1beta/models"
#: What the STT model returns when there is nothing to transcribe.
NO_SPEECH = "[none]"

STT_PROMPT = (
    "Transcribe this audio verbatim in English. It is a trader talking to a trading "
    "assistant about MNQ futures (terms like EMA, VWAP, long, short, ticks, stop, target). "
    "Return only the words actually spoken, no labels. Never guess or complete words. "
    f"If there is no clear human speech (silence, noise, breathing, music), return exactly "
    f"{NO_SPEECH}"
)
MAX_TTS_CHARS = 1500
TTS_RATE = 24_000


class VoiceError(RuntimeError):
    """A voice call failed for a reason other than key rotation."""


@dataclass
class Speech:
    pcm_b64: str
    sample_rate: int = TTS_RATE


def _post(client: httpx.Client, model: str, key: str, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(
        f"{API}/{model}:generateContent",
        headers={"x-goog-api-key": key, "content-type": "application/json"},
        json=body,
    )
    r.raise_for_status()  # HTTPStatusError carries .response.status_code for the pool
    out: dict[str, Any] = r.json()
    return out


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _parts(resp: dict[str, Any]) -> list[dict[str, Any]]:
    cands = resp.get("candidates") or []
    if not cands:
        raise VoiceError("Gemini returned no candidates")
    parts: list[dict[str, Any]] = (cands[0].get("content") or {}).get("parts") or []
    return parts


def speakable(text: str) -> str:
    """Text for TTS: markdown symbols dropped, capped so a long reply is summarized by length."""
    clean = text.replace("**", "").replace("`", "").replace("#", "").strip()
    return clean if len(clean) <= MAX_TTS_CHARS else clean[:MAX_TTS_CHARS].rsplit(" ", 1)[0] + "."


#: Statuses that mean "this model, not this key": retired (404) or overloaded (5xx).
MODEL_FALLBACK = {404, 500, 502, 503, 504}


def models(chain: str) -> list[str]:
    """``"a,b"`` -> ``["a", "b"]`` (blanks dropped, order kept)."""
    return [m.strip() for m in chain.split(",") if m.strip()]


class GeminiVoice:
    """Gemini STT and TTS over a rotating key pool."""

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self.pool = KeyPool(settings.gemini_keys, settings.gemini_key_cooldown_s)
        self.client = client or httpx.Client(timeout=60.0)

    @property
    def available(self) -> bool:
        return len(self.pool) > 0

    def _generate(self, chain: str, body: dict[str, Any]) -> dict[str, Any]:
        """Try each model in ``chain``; keys rotate inside each try (429/401/403)."""
        last: Exception | None = None
        for model in models(chain):
            try:
                return self.pool.call(lambda k, m=model: _post(self.client, m, k, body))
            except httpx.HTTPStatusError as e:
                if e.response.status_code not in MODEL_FALLBACK:
                    raise
                last = e
            except httpx.TimeoutException as e:
                last = e
        if last is None:
            raise VoiceError("no voice model configured")
        raise last

    def transcribe(self, audio: bytes, mime: str) -> str:
        body = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": STT_PROMPT},
                        {
                            "inline_data": {
                                "mime_type": mime,
                                "data": base64.b64encode(audio).decode(),
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {"temperature": 0.0},
        }
        resp = self._generate(self.settings.voice_stt_model, body)
        text = " ".join(p.get("text", "") for p in _parts(resp)).strip()
        return "" if NO_SPEECH in text or text.strip(" .\"'") == "" else text

    def _styled(self, text: str) -> str:
        style = self.settings.voice_tts_style.strip()
        return f"{style} {speakable(text)}" if style else speakable(text)

    def speak(self, text: str, voice: str | None = None) -> Speech:
        body = {
            "contents": [{"role": "user", "parts": [{"text": self._styled(text)}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice or self.settings.voice_tts_voice}
                    }
                },
            },
        }
        resp = self._generate(self.settings.voice_tts_model, body)
        for p in _parts(resp):
            data = (p.get("inlineData") or p.get("inline_data") or {}).get("data")
            if data:
                return Speech(pcm_b64=data)
        raise VoiceError("Gemini TTS returned no audio")
