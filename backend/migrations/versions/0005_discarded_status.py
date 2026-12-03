"""ADR-0015 §5.7: descartar un borrador es un borrado lógico (estado `discarded`, terminal e inmutable).

- CHECK de status y de published_at admiten `discarded`.
- Triggers (0002) reescritos: se agrega draft->discarded; discarded no cambia ni vuelve atrás.
En SQLite recrear la tabla (batch) borra sus triggers: se eliminan y se vuelven a crear. Las FK se desactivan
durante la recreación porque executions/uploads referencian recipe_versions.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

FROZEN = ("recipe_id", "version", "schema_version", "definition", "definition_sha256")
ST_NEW = "status IN ('draft','published','retired','discarded')"
PUB_NEW = "status IN ('draft','discarded') OR published_at IS NOT NULL"
ST_OLD = "status IN ('draft','published','retired')"
PUB_OLD = "status = 'draft' OR published_at IS NOT NULL"


def _pg_function(transitions: str) -> None:
    changed = " OR ".join(f"NEW.{c} IS DISTINCT FROM OLD.{c}" for c in FROZEN)
    op.execute(f"""
    CREATE OR REPLACE FUNCTION recipe_versions_guard() RETURNS trigger AS $$
    BEGIN
      IF TG_OP = 'DELETE' THEN
        IF OLD.status <> 'draft' THEN RAISE EXCEPTION 'RECIPE_VERSION_IMMUTABLE'; END IF;
        RETURN OLD;
      END IF;
      IF OLD.status <> 'draft' AND ({changed}) THEN RAISE EXCEPTION 'RECIPE_VERSION_IMMUTABLE'; END IF;
      IF NOT ((OLD.status, NEW.status) IN ({transitions})) THEN
        RAISE EXCEPTION 'RECIPE_VERSION_IMMUTABLE';
      END IF;
      RETURN NEW;
    END; $$ LANGUAGE plpgsql;
    """)


def _sqlite_triggers(status_when: str) -> None:
    changed = " OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in FROZEN)
    op.execute(f"""CREATE TRIGGER trg_recipe_versions_frozen BEFORE UPDATE ON recipe_versions
      WHEN OLD.status <> 'draft' AND ({changed})
      BEGIN SELECT RAISE(ABORT, 'RECIPE_VERSION_IMMUTABLE'); END""")
    op.execute(f"""CREATE TRIGGER trg_recipe_versions_status BEFORE UPDATE OF status ON recipe_versions
      WHEN NOT ({status_when})
      BEGIN SELECT RAISE(ABORT, 'RECIPE_VERSION_IMMUTABLE'); END""")
    op.execute("""CREATE TRIGGER trg_recipe_versions_nodelete BEFORE DELETE ON recipe_versions
      WHEN OLD.status <> 'draft'
      BEGIN SELECT RAISE(ABORT, 'RECIPE_VERSION_IMMUTABLE'); END""")


NEW_PAIRS = ("('draft','draft'),('draft','published'),('draft','discarded'),('published','published'),"
             "('published','retired'),('retired','retired'),('discarded','discarded')")
OLD_PAIRS = ("('draft','draft'),('draft','published'),('published','published'),"
             "('published','retired'),('retired','retired')")
SQLITE_NEW = ("(OLD.status = 'draft' AND NEW.status IN ('draft','published','discarded')) "
              "OR (OLD.status = 'published' AND NEW.status IN ('published','retired')) "
              "OR (OLD.status = 'retired' AND NEW.status = 'retired') "
              "OR (OLD.status = 'discarded' AND NEW.status = 'discarded')")
SQLITE_OLD = ("(OLD.status = 'draft' AND NEW.status IN ('draft','published')) "
              "OR (OLD.status = 'published' AND NEW.status IN ('published','retired')) "
              "OR (OLD.status = 'retired' AND NEW.status = 'retired')")


def _swap(st: str, pub: str, pairs: str, sqlite_when: str) -> None:
    d = op.get_bind().dialect.name
    if d == "postgresql":
        op.drop_constraint(op.f("ck_recipe_versions_status"), "recipe_versions", type_="check")
        op.drop_constraint(op.f("ck_recipe_versions_published_at"), "recipe_versions", type_="check")
        op.create_check_constraint(op.f("ck_recipe_versions_status"), "recipe_versions", st)
        op.create_check_constraint(op.f("ck_recipe_versions_published_at"), "recipe_versions", pub)
        _pg_function(pairs)
    elif d == "sqlite":
        for t in ("frozen", "status", "nodelete"):
            op.execute(f"DROP TRIGGER IF EXISTS trg_recipe_versions_{t}")
        op.execute("PRAGMA foreign_keys=OFF")  # recomendado por SQLite para recrear tablas (fuera de transacción)
        with op.batch_alter_table("recipe_versions") as b:
            b.drop_constraint(op.f("ck_recipe_versions_status"), type_="check")
            b.drop_constraint(op.f("ck_recipe_versions_published_at"), type_="check")
            b.create_check_constraint(op.f("ck_recipe_versions_status"), sa.text(st))
            b.create_check_constraint(op.f("ck_recipe_versions_published_at"), sa.text(pub))
        _sqlite_triggers(sqlite_when)
        bad = op.get_bind().execute(sa.text("PRAGMA foreign_key_check")).fetchall()
        op.execute("PRAGMA foreign_keys=ON")
        if bad:
            raise RuntimeError("La recreación de recipe_versions dejó claves foráneas rotas")


def upgrade() -> None:
    _swap(ST_NEW, PUB_NEW, NEW_PAIRS, SQLITE_NEW)


def downgrade() -> None:
    n = op.get_bind().execute(sa.text("SELECT count(*) FROM recipe_versions WHERE status = 'discarded'")).scalar()
    if n:
        raise RuntimeError("Hay versiones descartadas (auditoría): no se puede volver a 0004 sin perderlas")
    _swap(ST_OLD, PUB_OLD, OLD_PAIRS, SQLITE_OLD)
