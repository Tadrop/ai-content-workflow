"""Settings + per-client config loaders.

Per-client configs live in /config/clients/<client_id>.yaml.
Voice + KB namespaces are scoped strictly by client_id — no shared retrieval.
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Environment-backed app settings. Never hard-code secrets."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-4-7"

    voyage_api_key: str = ""
    voyage_model: str = "voyage-3-large"

    pinecone_api_key: str = ""
    pinecone_index_voice: str = "northstar-voice"
    pinecone_index_kb: str = "northstar-kb"

    copyscape_username: str = ""
    copyscape_api_key: str = ""
    copyscape_match_threshold: int = 10

    google_application_credentials: str = ""
    google_docs_parent_folder_id: str = ""

    app_log_level: str = "INFO"
    app_offline_mode: bool = False
    app_config_dir: str = "./config"
    app_output_dir: str = "./output"


@functools.lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return AppSettings()


class ClientConfig(BaseModel):
    """Per-client configuration. Voice + KB namespaces strictly scoped to client_id."""

    client_id: str
    display_name: str
    industry: str
    voice_namespace: str
    kb_namespace: str
    google_docs_template_id: str = ""

    ai_phrase_threshold: int = Field(default=2, ge=0)
    kl_divergence_threshold: float = Field(default=0.35, gt=0)
    plagiarism_match_threshold: int = Field(default=10, ge=0)

    taboo_phrases: list[str] = Field(default_factory=list)
    cta_default: str = ""

    def assert_isolation(self, other_client_id: str) -> None:
        if other_client_id == self.client_id:
            return
        raise PermissionError(
            f"Client isolation violated: tried to access {self.client_id} "
            f"resources from context {other_client_id}"
        )


def load_client_config(client_id: str, config_dir: str | Path | None = None) -> ClientConfig:
    base = Path(config_dir or get_settings().app_config_dir)
    path = base / "clients" / f"{client_id}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Client config not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data: dict[str, Any] = yaml.safe_load(fh) or {}
    return ClientConfig(**data)


def load_ai_phrases(config_dir: str | Path | None = None) -> list[str]:
    """Single source of truth: /config/ai_phrases.yaml."""
    base = Path(config_dir or get_settings().app_config_dir)
    path = base / "ai_phrases.yaml"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    phrases = data.get("phrases", [])
    if not isinstance(phrases, list):
        raise ValueError("ai_phrases.yaml: 'phrases' must be a list")
    return [str(p).strip().lower() for p in phrases if str(p).strip()]
