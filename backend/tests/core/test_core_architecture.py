import ast
import subprocess
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[2] / "app" / "core"
FORBIDDEN = ("fastapi", "starlette", "sqlalchemy", "redis", "rq", "uvicorn", "alembic", "psycopg")


def test_core_import_does_not_load_web_or_infra():
    code = (
        "import sys, app.core\n"
        f"bad=[m for m in sys.modules if m.split('.')[0] in {FORBIDDEN!r}]\n"
        "assert not bad, bad\n"
        "assert not [m for m in sys.modules if m.startswith('app.') and not m.startswith('app.core')]\n"
    )
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                       cwd=CORE.parents[1], env={"PYTHONPATH": str(CORE.parents[1])})
    assert r.returncode == 0, r.stderr


def test_core_sources_have_no_forbidden_imports_nor_dynamic_exec():
    for p in CORE.rglob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.level == 0:
                mods = [n.module or ""]
            else:
                mods = []
            for m in mods:
                assert m.split(".")[0] not in FORBIDDEN, (p, m)
                assert not (m.startswith("app.") and not m.startswith("app.core")), (p, m)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                assert n.func.id not in ("eval", "exec", "compile", "__import__"), (p, n.func.id)
