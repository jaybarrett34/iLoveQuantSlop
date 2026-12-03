"""Configuration, loaded once from environment variables and ``.env``.

Every path and switch the app uses lives here, so nothing reads ``os.environ``
directly.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ILQS_", env_file=".env", extra="ignore")

    data_dir: Path = Field(default=REPO_ROOT / "data_local")
    cache_dir: Path = Field(default=REPO_ROOT / "cache")
    artifacts_dir: Path = Field(default=REPO_ROOT / "artifacts")
    results_dir: Path = Field(default=REPO_ROOT / "results")
    strategies_dir: Path = Field(default=REPO_ROOT / "strategies")
    labels_dir: Path = Field(default=REPO_ROOT / "labels")
    notes_dir: Path = Field(default=REPO_ROOT / "corpus" / "notes")
    log_dir: Path = Field(default=REPO_ROOT / "logs")

    provider: str = "claude"  # ILQS_PROVIDER; "fake" runs the app with no keys or network
    default_model: str = "claude"  # registry key: claude | gemini | <added>
    claude_model: str = "sonnet"
    claude_bin: str = "claude"  # ILQS_CLAUDE_BIN; bare name (searched) or full path
    gemini_model: str = "gemini-3-flash-preview"
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    # Every Gemini use (chat provider and voice) rotates over GEMINI_API_KEYS="k1,k2,...",
    # merged with GEMINI_API_KEY. 429 cools a key down; 401/403 disables it for the process.
    gemini_api_keys: str | None = Field(default=None, alias="GEMINI_API_KEYS")
    gemini_key_cooldown_s: float = 60.0
    # Comma-separated chains, lightest first. A model that answers 404 (retired), 5xx
    # (overloaded) or times out hands over to the next one.
    voice_stt_model: str = "gemini-3.1-flash-lite,gemini-3-flash-preview"
    voice_tts_model: str = "gemini-3.8-flash-lite-tts,gemini-3.8-flash-tts"
    voice_tts_voice: str = "Kore"
    #: Optional delivery direction put before the text. Off by default: the current
    #: TTS models read it aloud instead of treating it as direction.
    voice_tts_style: str = ""

    @property
    def gemini_keys(self) -> list[str]:
        """Every Gemini key, in order, without duplicates or blanks."""
        raw = [*(self.gemini_api_keys or "").split(","), self.gemini_api_key or ""]
        return list(dict.fromkeys(k.strip() for k in raw if k and k.strip()))

    api_host: str = "127.0.0.1"
    api_port: int = 8765

    offline: bool = False  # demo mode: serve only cached LLM responses and recorded sessions
    allow_execution: bool = Field(default=False, alias="TSX_ALLOW_EXECUTION")
    tsx_user: str | None = Field(default=None, alias="TSX_USER")
    tsx_key: str | None = Field(default=None, alias="TSX_KEY")
    tsx_keychain_service: str | None = Field(default=None, alias="TSX_KEYCHAIN_SERVICE")
    tsx_account: str | None = Field(default=None, alias="TSX_ACCOUNT")

    # Practice (sim broker) only: auto-approve may release a guardrail-passing ticket without a
    # fitted calibrator, up to practice_auto_max_per_day. A live broker always uses the strict
    # policy below. ILQS_PRACTICE_RELAXED_AUTO=0 makes practice strict too.
    practice_relaxed_auto: bool = True
    practice_auto_max_per_day: int = 50
    # Seconds between bars of the simulated feed (60 = real time). ILQS_SYNTHETIC_BAR_SECONDS.
    synthetic_bar_seconds: float = 60.0

    auto_approve_min_conf: float = 0.60
    auto_approve_max_per_day: int = 3
    max_position: int = 2
    daily_loss_limit_usd: float = 2000.0
    flat_by_ct: str = "15:08"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
