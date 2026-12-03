"""audit_events solo admite INSERT: triggers que rechazan UPDATE/DELETE (y TRUNCATE en PostgreSQL).

Independiente de roles/permisos de la DB.

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    d = op.get_bind().dialect.name
    if d == "postgresql":
        op.execute("""CREATE FUNCTION audit_events_append_only() RETURNS trigger AS $$
          BEGIN RAISE EXCEPTION 'AUDIT_APPEND_ONLY'; END; $$ LANGUAGE plpgsql;""")
        op.execute("CREATE TRIGGER trg_audit_row BEFORE UPDATE OR DELETE ON audit_events "
                   "FOR EACH ROW EXECUTE FUNCTION audit_events_append_only();")
        op.execute("CREATE TRIGGER trg_audit_truncate BEFORE TRUNCATE ON audit_events "
                   "FOR EACH STATEMENT EXECUTE FUNCTION audit_events_append_only();")
    elif d == "sqlite":
        for ev in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER trg_audit_no_{ev.lower()} BEFORE {ev} ON audit_events
              BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END""")


def downgrade() -> None:
    d = op.get_bind().dialect.name
    if d == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_audit_truncate ON audit_events")
        op.execute("DROP TRIGGER IF EXISTS trg_audit_row ON audit_events")
        op.execute("DROP FUNCTION IF EXISTS audit_events_append_only()")
    elif d == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_audit_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_audit_no_delete")
