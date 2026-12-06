"""Runtime configuration, read from environment variables only."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc


@dataclass(frozen=True)
class Settings:
    """Runtime settings read once from environment variables."""

    env: str
    log_level: str
    rate_limit_per_min: int
    max_input_chars: int
    data_dir: Path
    i18n_dir: Path
    web_dir: Path

    @property
    def is_production(self) -> bool:
        """True when running on the production host."""
        return self.env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, read from the environment once."""
    return Settings(
        env=os.getenv("TRIPWIRE_ENV", "").strip() or "development",
        log_level=os.getenv("TRIPWIRE_LOG_LEVEL", "").strip().upper() or "INFO",
        rate_limit_per_min=_env_int("TRIPWIRE_RATE_LIMIT_PER_MIN", 30),
        max_input_chars=_env_int("TRIPWIRE_MAX_INPUT_CHARS", 8000),
        data_dir=ROOT_DIR / "data",
        i18n_dir=ROOT_DIR / "i18n",
        web_dir=ROOT_DIR / "web",
    )
