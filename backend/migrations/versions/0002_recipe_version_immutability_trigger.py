"""Inmutabilidad de recipe_versions a nivel DB (PostgreSQL y SQLite), independiente del ORM.

Reglas: published/retired nunca vuelven a draft ni published<-retired; recipe_id, version, schema_version,
definition y definition_sha256 no cambian tras publicar; no se borra una versión que no sea draft.

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

FROZEN = ("recipe_id", "version", "schema_version", "definition", "definition_sha256")


def upgrade() -> None:
    d = op.get_bind().dialect.name
    if d == "postgresql":
        changed = " OR ".join(f"NEW.{c} IS DISTINCT FROM OLD.{c}" for c in FROZEN)
        op.execute(f"""
        CREATE FUNCTION recipe_versions_guard() RETURNS trigger AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN
            IF OLD.status <> 'draft' THEN RAISE EXCEPTION 'RECIPE_VERSION_IMMUTABLE'; END IF;
            RETURN OLD;
          END IF;
          IF OLD.status <> 'draft' AND ({changed}) THEN RAISE EXCEPTION 'RECIPE_VERSION_IMMUTABLE'; END IF;
          IF NOT ((OLD.status, NEW.status) IN (('draft','draft'),('draft','published'),('published','published'),
                                               ('published','retired'),('retired','retired'))) THEN
            RAISE EXCEPTION 'RECIPE_VERSION_IMMUTABLE';
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        """)
        op.execute("CREATE TRIGGER trg_recipe_versions_guard BEFORE UPDATE OR DELETE ON recipe_versions "
                   "FOR EACH ROW EXECUTE FUNCTION recipe_versions_guard();")
    elif d == "sqlite":
        changed = " OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in FROZEN)
        op.execute(f"""CREATE TRIGGER trg_recipe_versions_frozen BEFORE UPDATE ON recipe_versions
          WHEN OLD.status <> 'draft' AND ({changed})
          BEGIN SELECT RAISE(ABORT, 'RECIPE_VERSION_IMMUTABLE'); END""")
        op.execute("""CREATE TRIGGER trg_recipe_versions_status BEFORE UPDATE OF status ON recipe_versions
          WHEN NOT ((OLD.status = 'draft' AND NEW.status IN ('draft','published'))
                 OR (OLD.status = 'published' AND NEW.status IN ('published','retired'))
                 OR (OLD.status = 'retired' AND NEW.status = 'retired'))
          BEGIN SELECT RAISE(ABORT, 'RECIPE_VERSION_IMMUTABLE'); END""")
        op.execute("""CREATE TRIGGER trg_recipe_versions_nodelete BEFORE DELETE ON recipe_versions
          WHEN OLD.status <> 'draft'
          BEGIN SELECT RAISE(ABORT, 'RECIPE_VERSION_IMMUTABLE'); END""")


def downgrade() -> None:
    d = op.get_bind().dialect.name
    if d == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_recipe_versions_guard ON recipe_versions")
        op.execute("DROP FUNCTION IF EXISTS recipe_versions_guard()")
    elif d == "sqlite":
        for t in ("frozen", "status", "nodelete"):
            op.execute(f"DROP TRIGGER IF EXISTS trg_recipe_versions_{t}")
