"""Application configuration loaded from environment / .env."""

from __future__ import annotations

import os
import tempfile
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Minimal runtime settings — single configured LLM, STT, Telegram, and SQLite."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=8000)
    log_level: str = Field(default="INFO")

    # Postgres (Supabase) connection string. When empty, a local SQLite file is used instead.
    database_url: str = Field(default="")
    sqlite_db_path: str = Field(default="data/runtime/microcraft.db")
    # Generated PDFs are also stored in the database; this folder is just scratch space.
    invoice_output_dir: str = Field(default="data/runtime/invoices")
    menu_catalog_path: str = Field(default="data/menu_catalog.json")
    recipes_bom_path: str = Field(default="data/recipes_bom.json")
    delivery_zones_path: str = Field(default="data/delivery_zones.json")

    # Single OpenAI-compatible LLM (explicit LLM_* overrides single provider config)
    llm_api_key: str = Field(default="")
    llm_base_url: str = Field(default="")
    llm_model: str = Field(default="")
    llm_timeout_sec: float = Field(default=25.0, ge=1.0)
    llm_primary_provider: str = Field(default="sandbase")

    # Provider-specific env aliases (resolved strictly for llm_primary_provider; no failover)
    sandbase_api_key: str = Field(default="")
    sandbase_base_url: str = Field(default="https://api.sandbase.ai/v1")
    sandbase_model: str = Field(default="deepseek/deepseek-v4.1-flash")

    coarena_api_key: str = Field(default="")
    coarena_base_url: str = Field(default="https://coarena.ai/api/v1")
    coarena_model: str = Field(default="deepseek-v4-1-flash-1017")

    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-4o-mini")

    cloudflare_account_id: str = Field(default="")
    cloudflare_api_token: str = Field(default="")
    cloudflare_model: str = Field(default="@cf/openai/gpt-oss-120b")
    cloudflare_base_url: str = Field(default="https://api.cloudflare.com/client/v4")

    # Single STT provider (ElevenLabs Scribe v2; no fallback)
    elevenlabs_api_key: str = Field(default="")
    elevenlabs_scribe_model: str = Field(default="scribe_v2")

    # Telegram Bot API
    telegram_bot_token: str = Field(default="")
    telegram_mode: str = Field(default="polling")
    telegram_webhook_secret: str = Field(default="")
    telegram_webhook_url: str = Field(default="")
    telegram_api_base_url: str = Field(default="https://api.telegram.org")
    owner_telegram_chat_id: str = Field(default="")

    # Bakery settings
    bakery_name_ar: str = Field(default="مخبز وحلويات الجادور البيتي")
    bakery_name_en: str = Field(default="MicroCraft Artisan Bakery")
    timezone: str = Field(default="Asia/Amman")
    max_oven_units_per_slot: int = Field(default=6, ge=1)
    max_tool_rounds: int = Field(default=5, ge=1)

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def sqlite_db_file(self) -> Path:
        return self.resolve_path(self.sqlite_db_path)

    @property
    def invoice_dir_path(self) -> Path:
        if self.serverless:
            return Path(tempfile.gettempdir()) / "microcraft-invoices"
        return self.resolve_path(self.invoice_output_dir)

    @property
    def resolved_llm(self) -> tuple[str, str, str]:
        """Return (base_url, api_key, model) for the single active LLM provider."""
        if self.llm_api_key.strip() and self.llm_base_url.strip() and self.llm_model.strip():
            return (
                self.llm_base_url.strip().rstrip("/"),
                self.llm_api_key.strip(),
                self.llm_model.strip(),
            )

        provider = self.llm_primary_provider.strip().lower()
        if provider == "sandbase":
            return (
                self.sandbase_base_url.strip().rstrip("/"),
                self.sandbase_api_key.strip().strip("<>"),
                self.sandbase_model.strip(),
            )
        if provider == "coarena":
            return (
                self.coarena_base_url.strip().rstrip("/"),
                self.coarena_api_key.strip().strip("<>"),
                self.coarena_model.strip(),
            )
        if provider == "openai":
            return (
                "https://api.openai.com/v1",
                self.openai_api_key.strip(),
                self.openai_model.strip(),
            )
        if provider == "cloudflare":
            acc = self.cloudflare_account_id.strip()
            base = f"{self.cloudflare_base_url.strip().rstrip('/')}/accounts/{acc}/ai/v1" if acc else ""
            return (base, self.cloudflare_api_token.strip(), self.cloudflare_model.strip())

        return (
            self.llm_base_url.strip().rstrip("/"),
            self.llm_api_key.strip(),
            self.llm_model.strip(),
        )

    @property
    def serverless(self) -> bool:
        """True on Vercel: read-only disk (except /tmp), no background tasks, webhook only."""
        return bool(os.environ.get("VERCEL"))

    def ensure_runtime_dirs(self) -> None:
        if self.serverless and not self.database_url.strip():
            raise RuntimeError(
                "DATABASE_URL is required on Vercel (the disk is read-only). "
                "Set it to your Supabase connection string."
            )
        if not self.database_url.strip():
            self.sqlite_db_file.parent.mkdir(parents=True, exist_ok=True)
        self.invoice_dir_path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_runtime_dirs()
    return settings
