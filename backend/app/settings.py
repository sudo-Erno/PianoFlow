"""Configuración por variables de entorno (docs/architecture.md §6). Falla al arrancar si es insegura."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class SettingsError(ValueError):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PIANOFLOW_", populate_by_name=True, extra="ignore")

    # Fail-closed: sin PIANOFLOW_ENV explícito se asume production (dev_auth y backend thread quedan prohibidos).
    env: Literal["development", "test", "staging", "production"] = "production"
    # Autenticación simulada: SOLO development/test (ADR-0005). Default false.
    dev_auth: bool = False
    database_url: str = Field(
        default="sqlite:///./var/pianoflow-dev.db",
        validation_alias=AliasChoices("DATABASE_URL", "PIANOFLOW_DATABASE_URL", "database_url"),
    )
    storage_dir: Path = Path("./var/storage")
    job_backend: Literal["thread", "rq"] = "thread"
    redis_url: str | None = Field(
        default=None, validation_alias=AliasChoices("REDIS_URL", "PIANOFLOW_REDIS_URL", "redis_url")
    )
    rq_queue_name: str = "default"
    recipes_dir: Path = REPO_ROOT / "recipes" / "examples"
    auto_migrate: bool | None = None  # default: True en development/test

    max_upload_mb: int = Field(default=20, ge=1)
    max_execution_mb: int = Field(default=100, ge=1)  # suma de archivos de una ejecución
    max_rows: int = Field(default=200_000, ge=1)
    upload_ttl_hours: int = Field(default=24, ge=1)
    artifact_ttl_days: int = Field(default=7, ge=1)
    job_timeout_s: int = Field(default=600, ge=1)
    max_active_executions_per_user: int = Field(default=3, ge=1)
    max_active_uploads_per_user: int = Field(default=20, ge=1)
    purge_interval_s: int = Field(default=3600, ge=1)
    thread_workers: int = Field(default=2, ge=1)
    upload_validation_concurrency: int = Field(default=2, ge=1)

    @model_validator(mode="after")
    def _safe(self) -> Settings:
        if self.dev_auth and self.env not in ("development", "test"):
            raise SettingsError("PIANOFLOW_DEV_AUTH=true solo es válido con PIANOFLOW_ENV=development o test")
        if self.env == "production" and self.job_backend == "thread":
            raise SettingsError("El backend de jobs 'thread' no es válido en producción")
        if self.job_backend == "rq" and not self.redis_url:
            raise SettingsError("REDIS_URL es obligatoria con PIANOFLOW_JOB_BACKEND=rq")
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_execution_bytes(self) -> int:
        return self.max_execution_mb * 1024 * 1024

    @property
    def migrate_on_start(self) -> bool:
        if self.auto_migrate is not None:
            return self.auto_migrate
        return self.env in ("development", "test")

    @property
    def docs_enabled(self) -> bool:
        return self.env in ("development", "test")

    @property
    def dev_seed_enabled(self) -> bool:
        return self.dev_auth


@lru_cache
def get_settings() -> Settings:
    return Settings()
