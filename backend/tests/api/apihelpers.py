from __future__ import annotations

import time
import uuid
from pathlib import Path

from app.settings import Settings

REPO = Path(__file__).resolve().parents[3]
FIX = REPO / "fixtures" / "synthetic" / "demo_prestamos"
RECIPES = REPO / "recipes" / "examples"
OP = {"X-Dev-User": "op_demo"}
OTHER = {"X-Dev-User": "op_otro_sector"}
ADMIN = {"X-Dev-User": "admin_demo"}
AUDITOR = {"X-Dev-User": "auditor_demo"}


def make_settings(tmp_path: Path, **kw) -> Settings:
    base = dict(env="test", dev_auth=True, database_url=f"sqlite:///{tmp_path}/t.db",
                storage_dir=tmp_path / "storage", recipes_dir=RECIPES, job_backend="thread")
    base.update(kw)
    return Settings(**base)


def upload(client, name: str, input_id: str, headers=OP, recipe_id="demo_prestamos", **extra):
    path = FIX / name
    with open(path, "rb") as f:
        return client.post("/api/v1/uploads", headers=headers,
                           data={"recipe_id": recipe_id, "input_id": input_id, **extra},
                           files={"file": (name, f, "application/octet-stream")})


def make_uploads(client, ventas="ventas_ok.xlsx", turnos="turnos_ok.xlsx", headers=OP) -> dict[str, str]:
    r1 = upload(client, ventas, "ventas", headers)
    r2 = upload(client, turnos, "turnos", headers)
    assert r1.status_code == 201 and r2.status_code == 201, (r1.text, r2.text)
    return {"ventas": r1.json()["upload_id"], "turnos": r2.json()["upload_id"]}


def start(client, uploads, headers=OP, key=None, version=1):
    return client.post("/api/v1/executions", headers=headers, json={
        "recipe_id": "demo_prestamos", "recipe_version": version, "uploads": uploads,
        "idempotency_key": key or str(uuid.uuid4())})


def wait_terminal(client, execution_id, headers=OP, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        r = client.get(f"/api/v1/executions/{execution_id}", headers=headers)
        assert r.status_code == 200
        if r.json()["status"] not in ("queued", "running"):
            return r.json()
        time.sleep(0.05)
    raise AssertionError("timeout esperando la ejecución")
