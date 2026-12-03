"""Voice routes: Gemini speech-to-text and text-to-speech for dictation and hands-free mode.

Audio comes in as base64 (one recorded clip) and goes out as base64 PCM. Keys stay on the
server and rotate through ``KeyPool``; the app never sees one.
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable
from typing import Annotated, TypeVar

import httpx
from fastapi import APIRouter, Depends, Request

from ilqs.api.context import AppContext, ctx
from ilqs.api.schemas import (
    SpeakRequest,
    SpeakResult,
    TranscribeRequest,
    TranscribeResult,
    VoiceStatus,
)
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.llm.keypool import NoHealthyKeyError
from ilqs.voice.gemini_voice import GeminiVoice, VoiceError

router = APIRouter()
Ctx = Annotated[AppContext, Depends(ctx)]


def voice(request: Request, c: Ctx) -> GeminiVoice:
    """One ``GeminiVoice`` per app, so the key pool's cooldowns persist across calls."""
    v: GeminiVoice | None = getattr(request.app.state, "voice", None)
    if v is None:
        v = GeminiVoice(c.services.settings)
        request.app.state.voice = v
    return v


Voice = Annotated[GeminiVoice, Depends(voice)]


T = TypeVar("T")


def _run(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except NoHealthyKeyError as e:
        code = ErrorCode.E_CONFIG if e.retry_in_s is None else ErrorCode.E_PROVIDER_RATE_LIMIT
        raise IlqsError(code, str(e)) from e
    except httpx.TimeoutException as e:
        raise IlqsError(ErrorCode.E_PROVIDER_TIMEOUT, "Gemini voice timed out") from e
    except (httpx.HTTPError, VoiceError) as e:
        raise IlqsError(ErrorCode.E_PROVIDER_ERROR, f"Gemini voice failed: {e}"[:300]) from e


@router.get("/voice/status", response_model=VoiceStatus)
def voice_status(v: Voice) -> VoiceStatus:
    """Whether voice works: how many Gemini keys, how many usable now. Never returns a key."""
    rows = v.pool.status()
    s = v.settings
    return VoiceStatus(
        available=v.available,
        keys=len(rows),
        healthy=sum(r["state"] == "ok" for r in rows),
        stt_model=s.voice_stt_model.split(",")[0].strip(),
        tts_model=s.voice_tts_model.split(",")[0].strip(),
    )


@router.post("/voice/transcribe", response_model=TranscribeResult)
def transcribe(req: TranscribeRequest, v: Voice) -> TranscribeResult:
    """One clip of speech to text."""
    try:
        audio = base64.b64decode(req.audio_b64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise IlqsError(ErrorCode.E_DATA_INVALID, "audio_b64 is not base64") from e
    mime = req.mime.split(";")[0]
    return TranscribeResult(text=_run(lambda: v.transcribe(audio, mime)))


@router.post("/voice/speak", response_model=SpeakResult)
def speak(req: SpeakRequest, v: Voice) -> SpeakResult:
    """Text to 16-bit mono PCM."""
    out = _run(lambda: v.speak(req.text, req.voice))
    return SpeakResult(pcm_b64=out.pcm_b64, sample_rate=out.sample_rate)
