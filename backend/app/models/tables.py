"""Tablas (docs/api-contract.md §9). UUID como CHAR(36) string; enums como VARCHAR + CHECK."""

from __future__ import annotations

from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy import event, inspect
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, JSONType, UTCDateTime, new_id, utcnow


def _id() -> Mapped[str]:
    return mapped_column(sa.String(36), primary_key=True, default=new_id)


def _fk(target: str, nullable: bool = False) -> Mapped[str]:
    return mapped_column(sa.String(36), sa.ForeignKey(target), nullable=nullable)


def _created() -> Mapped[datetime]:
    return mapped_column(UTCDateTime, nullable=False, default=utcnow)


class Sector(Base):
    __tablename__ = "sectors"
    id: Mapped[str] = _id()
    code: Mapped[str] = mapped_column(sa.String(64), unique=True)
    name: Mapped[str] = mapped_column(sa.String(120))
    created_at: Mapped[datetime] = _created()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        sa.CheckConstraint("role IN ('operator','admin','auditor')", name="role"),
        sa.Index("ix_users_sector_id", "sector_id"),
    )
    id: Mapped[str] = _id()
    username: Mapped[str] = mapped_column(sa.String(64), unique=True)
    external_subject: Mapped[str | None] = mapped_column(sa.String(255), unique=True)
    display_name: Mapped[str] = mapped_column(sa.String(120))
    role: Mapped[str] = mapped_column(sa.String(16))
    sector_id: Mapped[str] = _fk("sectors.id")
    is_active: Mapped[bool] = mapped_column(sa.Boolean, default=True, server_default=sa.true())
    created_at: Mapped[datetime] = _created()
    sector: Mapped[Sector] = relationship()


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (sa.Index("ix_recipes_sector_id", "sector_id"),)
    id: Mapped[str] = _id()
    recipe_key: Mapped[str] = mapped_column(sa.String(64), unique=True)
    sector_id: Mapped[str] = _fk("sectors.id")
    display_name: Mapped[str] = mapped_column(sa.String(80))
    created_at: Mapped[datetime] = _created()
    sector: Mapped[Sector] = relationship()
    versions: Mapped[list[RecipeVersion]] = relationship(back_populates="recipe")


class RecipeVersion(Base):
    __tablename__ = "recipe_versions"
    __table_args__ = (
        sa.UniqueConstraint("recipe_id", "version", name="uq_recipe_versions_recipe_id_version"),
        sa.CheckConstraint("version >= 1", name="version_pos"),
        sa.CheckConstraint("status IN ('draft','published','retired','discarded')", name="status"),
        sa.CheckConstraint("source IN ('seed','admin')", name="source"),
        sa.CheckConstraint("status IN ('draft','discarded') OR published_at IS NOT NULL", name="published_at"),
        sa.Index(
            "uq_recipe_versions_one_published",
            "recipe_id",
            unique=True,
            sqlite_where=sa.text("status = 'published'"),
            postgresql_where=sa.text("status = 'published'"),
        ),
    )
    id: Mapped[str] = _id()
    recipe_id: Mapped[str] = _fk("recipes.id")
    version: Mapped[int] = mapped_column(sa.Integer)
    schema_version: Mapped[str] = mapped_column(sa.String(8))
    definition: Mapped[dict] = mapped_column(JSONType)
    definition_sha256: Mapped[str] = mapped_column(sa.String(64))
    status: Mapped[str] = mapped_column(sa.String(16))
    source: Mapped[str] = mapped_column(sa.String(16))
    created_by: Mapped[str | None] = _fk("users.id", nullable=True)
    created_at: Mapped[datetime] = _created()
    published_by: Mapped[str | None] = _fk("users.id", nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=utcnow)  # NULL en versiones seed
    recipe: Mapped[Recipe] = relationship(back_populates="versions")


class ImmutableRecipeVersionError(Exception):
    code = "RECIPE_VERSION_IMMUTABLE"


_FROZEN = ("recipe_id", "version", "schema_version", "definition", "definition_sha256")
_ALLOWED = {("draft", "draft"), ("draft", "published"), ("draft", "discarded"), ("published", "published"),
            ("published", "retired"), ("retired", "retired"), ("discarded", "discarded")}


@event.listens_for(RecipeVersion, "before_update")
def _guard_immutable(mapper, connection, target: RecipeVersion) -> None:
    attrs = inspect(target).attrs
    old = attrs.status.history.deleted[0] if attrs.status.history.deleted else target.status
    if (old, target.status) not in _ALLOWED:
        raise ImmutableRecipeVersionError("Transición de estado de versión no permitida")
    if old != "draft" and any(attrs[c].history.has_changes() for c in _FROZEN):
        raise ImmutableRecipeVersionError("Una versión publicada no se puede modificar")


@event.listens_for(RecipeVersion, "before_delete")
def _guard_delete(mapper, connection, target: RecipeVersion) -> None:
    if target.status != "draft":
        raise ImmutableRecipeVersionError("Una versión publicada no se puede eliminar")


class Upload(Base):
    __tablename__ = "uploads"
    __table_args__ = (
        sa.CheckConstraint("size_bytes >= 0", name="size"),
        sa.CheckConstraint("validation_status IN ('valid','valid_with_warnings','invalid')", name="vstatus"),
        sa.Index("ix_uploads_owner_created", "owner_user_id", "created_at"),
        sa.Index(
            "ix_uploads_expires_active",
            "expires_at",
            sqlite_where=sa.text("deleted_at IS NULL"),
            postgresql_where=sa.text("deleted_at IS NULL"),
        ),
    )
    id: Mapped[str] = _id()
    owner_user_id: Mapped[str] = _fk("users.id")
    sector_id: Mapped[str] = _fk("sectors.id")
    recipe_version_id: Mapped[str] = _fk("recipe_versions.id")
    input_id: Mapped[str] = mapped_column(sa.String(32))
    original_filename: Mapped[str] = mapped_column(sa.String(255))
    storage_key: Mapped[str | None] = mapped_column(sa.String(80), unique=True)
    sha256: Mapped[str] = mapped_column(sa.String(64))
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger)
    validation_status: Mapped[str] = mapped_column(sa.String(24))
    validation_report: Mapped[dict] = mapped_column(JSONType)
    row_count: Mapped[int | None] = mapped_column(sa.Integer)
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    recipe_version: Mapped[RecipeVersion] = relationship()


class Execution(Base):
    __tablename__ = "executions"
    __table_args__ = (
        sa.UniqueConstraint("owner_user_id", "idempotency_key", name="uq_executions_owner_idempotency"),
        sa.CheckConstraint(
            "status IN ('queued','running','succeeded','succeeded_with_warnings','failed','expired')",
            name="status",
        ),
        sa.CheckConstraint(
            "finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at", name="times"
        ),
        sa.Index("ix_executions_owner_created", "owner_user_id", "created_at"),
        sa.Index("ix_executions_sector_created", "sector_id", "created_at"),
        sa.Index("ix_executions_status", "status"),
        sa.Index("ix_executions_recipe_version_id", "recipe_version_id"),
    )
    id: Mapped[str] = _id()
    recipe_version_id: Mapped[str] = _fk("recipe_versions.id")
    owner_user_id: Mapped[str] = _fk("users.id")
    sector_id: Mapped[str] = _fk("sectors.id")
    status: Mapped[str] = mapped_column(sa.String(32))
    idempotency_key: Mapped[str] = mapped_column(sa.String(36))
    request_fingerprint: Mapped[str] = mapped_column(sa.String(64))
    job_id: Mapped[str | None] = mapped_column(sa.String(64))
    attempt: Mapped[int] = mapped_column(sa.Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    period_from: Mapped[date | None] = mapped_column(sa.Date)
    period_to: Mapped[date | None] = mapped_column(sa.Date)
    summary: Mapped[dict | None] = mapped_column(JSONType)
    metrics: Mapped[dict | None] = mapped_column(JSONType)
    issues: Mapped[list | None] = mapped_column(JSONType)
    error_code: Mapped[str | None] = mapped_column(sa.String(64))
    is_test: Mapped[bool] = mapped_column(sa.Boolean, default=False, server_default=sa.false())
    definition_sha256: Mapped[str | None] = mapped_column(sa.String(64))  # hash de la definición ejecutada
    recipe_version: Mapped[RecipeVersion] = relationship()
    owner: Mapped[User] = relationship()
    sector: Mapped[Sector] = relationship()
    inputs: Mapped[list[ExecutionInput]] = relationship(back_populates="execution")
    artifacts: Mapped[list[Artifact]] = relationship(back_populates="execution")


class ExecutionInput(Base):
    __tablename__ = "execution_inputs"
    execution_id: Mapped[str] = mapped_column(sa.ForeignKey("executions.id"), primary_key=True)
    input_id: Mapped[str] = mapped_column(sa.String(32), primary_key=True)
    position: Mapped[int] = mapped_column(sa.Integer, primary_key=True, default=1, server_default="1")  # base 1
    upload_id: Mapped[str] = _fk("uploads.id")
    sha256: Mapped[str] = mapped_column(sa.String(64))
    execution: Mapped[Execution] = relationship(back_populates="inputs")
    upload: Mapped[Upload] = relationship()


class Artifact(Base):
    __tablename__ = "artifacts"
    __table_args__ = (
        sa.UniqueConstraint("execution_id", "kind", name="uq_artifacts_execution_kind"),
        sa.CheckConstraint("kind IN ('report','issues','manifest')", name="kind"),
        sa.Index(
            "ix_artifacts_expires_active",
            "expires_at",
            sqlite_where=sa.text("deleted_at IS NULL"),
            postgresql_where=sa.text("deleted_at IS NULL"),
        ),
    )
    id: Mapped[str] = _id()
    execution_id: Mapped[str] = _fk("executions.id")
    kind: Mapped[str] = mapped_column(sa.String(16))
    storage_key: Mapped[str | None] = mapped_column(sa.String(80), unique=True)
    sha256: Mapped[str] = mapped_column(sa.String(64))
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger)
    media_type: Mapped[str] = mapped_column(sa.String(100))
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    execution: Mapped[Execution] = relationship(back_populates="artifacts")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        sa.Index("ix_audit_entity", "entity_type", "entity_id", "occurred_at"),
        sa.Index("ix_audit_actor", "actor_user_id", "occurred_at"),
        sa.Index("ix_audit_occurred", "occurred_at"),
    )
    id: Mapped[int] = mapped_column(sa.BigInteger().with_variant(sa.Integer, "sqlite"), primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    actor_user_id: Mapped[str | None] = _fk("users.id", nullable=True)
    sector_id: Mapped[str | None] = _fk("sectors.id", nullable=True)
    event_type: Mapped[str] = mapped_column(sa.String(64))
    entity_type: Mapped[str] = mapped_column(sa.String(32))
    entity_id: Mapped[str] = mapped_column(sa.String(64))
    data: Mapped[dict] = mapped_column(JSONType)
    correlation_id: Mapped[str | None] = mapped_column(sa.String(64))
