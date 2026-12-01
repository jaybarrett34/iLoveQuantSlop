"""Voice routes and the Gemini key pool, with a fake HTTP transport (no network)."""

from __future__ import annotations

import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from ilqs.core.settings import Settings
from ilqs.voice.gemini_voice import GeminiVoice
from ilqs.voice.keypool import KeyPool, NoHealthyKeyError


def _err(code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "https://x")
    return httpx.HTTPStatusError("x", request=req, response=httpx.Response(code, request=req))


def test_pool_rotates_past_rate_limited_and_bad_keys() -> None:
    now = [0.0]
    pool = KeyPool(["a", "b", "c"], cooldown_s=30, clock=lambda: now[0])
    tried: list[str] = []

    def fn(k: str) -> str:
        tried.append(k)
        if k == "a":
            raise _err(429)
        if k == "b":
            raise _err(403)
        return k

    assert pool.call(fn) == "c"
    states = {r["id"][:5]: r["state"] for r in pool.status()}
    assert states == {"key#1": "cooling", "key#2": "disabled", "key#3": "ok"}
    assert all("a" not in str(r["id"]).split("...")[0] for r in pool.status())


def test_pool_without_keys_says_so() -> None:
    with pytest.raises(NoHealthyKeyError, match="GEMINI_API_KEYS"):
        KeyPool([]).call(lambda k: k)


def test_settings_merge_key_list_and_single_key() -> None:
    s = Settings.model_validate({"GEMINI_API_KEYS": "k1, k2,k1", "GEMINI_API_KEY": "k3"})
    assert s.voice_keys == ["k1", "k2", "k3"]


def _voice(settings: Settings, keys: str) -> GeminiVoice:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.headers["x-goog-api-key"])
        body = json.loads(req.content)
        if req.headers["x-goog-api-key"] == "bad":
            return httpx.Response(429, json={})
        if "responseModalities" in body["generationConfig"]:
            part = {"inlineData": {"mimeType": "audio/pcm", "data": "AAAA"}}
        else:
            part = {"text": "buy one at the twenty EMA"}
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [part]}}]})

    s = settings.model_copy(update={"gemini_api_keys": keys})
    v = GeminiVoice(s, httpx.Client(transport=httpx.MockTransport(handler)))
    v.seen = seen  # type: ignore[attr-defined]
    return v


def test_transcribe_and_speak_through_the_routes(client: TestClient, settings: Settings) -> None:
    v = _voice(settings, "bad,good")
    client.app.state.voice = v
    status = client.get("/voice/status").json()
    assert status["keys"] == 2
    audio = base64.b64encode(b"fake-opus").decode()
    r = client.post(
        "/voice/transcribe", json={"audio_b64": audio, "mime": "audio/webm;codecs=opus"}
    )
    assert r.json() == {"text": "buy one at the twenty EMA"}
    r = client.post("/voice/speak", json={"text": "**Long** one at 20000."})
    assert r.json() == {"pcm_b64": "AAAA", "sample_rate": 24000}
    assert "good" in v.seen  # type: ignore[attr-defined]


def test_voice_without_keys_is_a_config_error(client: TestClient, settings: Settings) -> None:
    client.app.state.voice = _voice(settings, "")
    r = client.post("/voice/speak", json={"text": "hi"})
    assert r.status_code >= 400
    assert r.json()["error_code"] == "E_CONFIG"
