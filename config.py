from __future__ import annotations

import os
from functools import lru_cache

from pydantic import BaseModel, Field


class Settings(BaseModel):
    app_name: str = "EVALOS"
    app_version: str = "0.1.0"
    debug: bool = Field(default_factory=lambda: os.getenv("EVALOS_DEBUG", "false").lower() == "true")

    database_url: str = Field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "sqlite:///./evalos.db",
        )
    )
    redis_url: str = Field(default_factory=lambda: os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    chroma_path: str = Field(default_factory=lambda: os.getenv("CHROMA_PATH", "./chroma_store"))

    model_name: str = Field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"))
    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = Field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.0-flash"))
    gemini_timeout_s: int = Field(default_factory=lambda: int(os.getenv("GEMINI_TIMEOUT_S", "20")))
    require_api_key: bool = Field(default_factory=lambda: os.getenv("EVALOS_REQUIRE_API_KEY", "false").lower() == "true")
    api_keys: str = Field(default_factory=lambda: os.getenv("EVALOS_API_KEYS", ""))
    fdg_min_tokens: int = Field(default_factory=lambda: int(os.getenv("EVALOS_FDG_MIN_TOKENS", "120")))
    fdg_min_claims: int = Field(default_factory=lambda: int(os.getenv("EVALOS_FDG_MIN_CLAIMS", "3")))
    fdg_min_parse_confidence: float = Field(default_factory=lambda: float(os.getenv("EVALOS_FDG_MIN_PARSE_CONFIDENCE", "60")))
    fdg_min_page_coverage: float = Field(default_factory=lambda: float(os.getenv("EVALOS_FDG_MIN_PAGE_COVERAGE", "0.8")))
    fdg_min_slide_coverage: float = Field(default_factory=lambda: float(os.getenv("EVALOS_FDG_MIN_SLIDE_COVERAGE", "0.8")))
    strict_verification_adequacy_min: float = Field(
        default_factory=lambda: float(os.getenv("EVALOS_STRICT_VERIFICATION_ADEQUACY_MIN", "80"))
    )
    strict_verification_confidence_min: float = Field(
        default_factory=lambda: float(os.getenv("EVALOS_STRICT_VERIFICATION_CONFIDENCE_MIN", "70"))
    )
    python_exec_timeout_s: int = Field(default_factory=lambda: int(os.getenv("EVALOS_PYTHON_EXEC_TIMEOUT_S", "4")))
    enable_python_exec_verification: bool = Field(
        default_factory=lambda: os.getenv("EVALOS_ENABLE_PYTHON_EXEC_VERIFICATION", "true").lower() == "true"
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
