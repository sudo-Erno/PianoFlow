from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.desktop import desktop_app

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def desktop(tmp_path):
    bundle = tmp_path / "bundle"
    (bundle / "web" / "assets").mkdir(parents=True)
    (bundle / "web" / "index.html").write_text("<html>PianoFlow</html>")
    (bundle / "web" / "assets" / "app.js").write_text("/* asset */")
    import shutil

    shutil.copytree(ROOT / "recipes", bundle / "recipes")
    app = desktop_app(bundle, tmp_path / "datos con espacios")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def test_desktop_routes_and_identity(desktop):
    for path in ("/", "/historial", "/admin/recetas", "/procesos/demo_prestamos"):
        response = desktop.get(path)
        assert response.status_code == 200
        assert "<html>PianoFlow</html>" in response.text
        assert response.headers["cache-control"] == "no-store"
    assert desktop.get("/assets/app.js").text == "/* asset */"
    assert desktop.get("/api/v1/health/ready").status_code == 200
    assert desktop.get("/api/v1/me").status_code == 401
    me = desktop.get("/api/v1/me", headers={"X-Dev-User": "op_demo"}).json()
    assert me["username"] == "op_demo" and me["dev_auth"]
    settings = desktop.app.state.runtime.settings
    assert settings.job_backend == "thread" and settings.storage_dir.name == "storage"
    assert settings.storage_dir.parent.name == "datos con espacios"


def test_desktop_rejects_other_hosts_origins_and_unknown_files(desktop):
    assert desktop.get("/", headers={"Host": "attacker.example"}).status_code == 400
    assert desktop.get("/", headers={"Origin": "https://attacker.example"}).status_code == 403
    assert desktop.get("/", headers={"Origin": "http://127.0.0.1"}).status_code == 200
    for path in ("/api/no-existe", "/api", "/backend/alembic.ini", "/missing.js", "/assets/missing.js"):
        assert desktop.get(path).status_code == 404
