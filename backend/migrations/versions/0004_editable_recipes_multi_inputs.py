"""ADR-0015: recetas editables (draft), ejecuciones de prueba y entradas de varios archivos.

- recipe_versions.updated_at (created_by ya existía desde 0001).
- executions.is_test, executions.definition_sha256.
- execution_inputs.position; PK (execution_id, input_id, position).

El trigger de inmutabilidad (0002) ya permite UPDATE de definition solo en draft; no se toca. En SQLite no se usa
batch sobre recipe_versions porque recrear la tabla borraría sus triggers.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recipe_versions", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("executions", sa.Column("is_test", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("executions", sa.Column("definition_sha256", sa.String(length=64), nullable=True))
    op.execute("UPDATE executions SET definition_sha256 = (SELECT rv.definition_sha256 FROM recipe_versions rv "
               "WHERE rv.id = executions.recipe_version_id)")
    op.add_column("execution_inputs", sa.Column("position", sa.Integer(), server_default="1", nullable=False))
    with op.batch_alter_table("execution_inputs") as b:
        b.drop_constraint("pk_execution_inputs", type_="primary")
        b.create_primary_key("pk_execution_inputs", ["execution_id", "input_id", "position"])


def downgrade() -> None:
    with op.batch_alter_table("execution_inputs") as b:
        b.drop_constraint("pk_execution_inputs", type_="primary")
        b.create_primary_key("pk_execution_inputs", ["execution_id", "input_id"])
        b.drop_column("position")
    op.drop_column("executions", "definition_sha256")
    op.drop_column("executions", "is_test")
    op.drop_column("recipe_versions", "updated_at")
