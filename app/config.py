from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All values sourced from env / Vault-injected env at container start.

    Per [[all-credentials-in-vault]]: no literal secrets in this file, in
    docker-compose, or in Dockerfile ENV. The compose service must inject
    DISCORD_WEBHOOK_URL and DATABASE_URL via an entrypoint that reads
    `vault kv get` at runtime.
    """

    model_config = SettingsConfigDict(env_prefix="DISPATCH_STATUS_", extra="ignore")

    database_url: str | None = None  # postgresql://... ; unset => in-memory store (dev/test)
    discord_webhook_url: str | None = None  # unset => digest logged only, not posted
    discord_interval_seconds: int = 15 * 60
    port: int = 9160


settings = Settings()
