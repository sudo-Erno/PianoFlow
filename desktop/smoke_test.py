"""Exercise the extracted Windows package via HTTP, using only the stdlib."""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import time
import uuid
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def wait_port(data: Path) -> str:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            port = int((data / "port.txt").read_text())
            url = f"http://127.0.0.1:{port}"
            with urlopen(url + "/api/v1/health/ready", timeout=2) as response:
                if response.status == 200:
                    return url
        except (OSError, ValueError, URLError):
            time.sleep(0.2)
    log = data / "pianoflow.log"
    raise AssertionError(f"Startup timed out. Log:\n{log.read_text(errors='replace') if log.exists() else 'missing'}")


def check(package: Path, data: Path) -> str:
    url = wait_port(data)

    def request(path, body=None, content_type="application/json"):
        headers = {"X-Dev-User": "op_demo"}
        if body is not None:
            headers["Content-Type"] = content_type
        return urlopen(Request(url + path, data=body, headers=headers), timeout=60)

    def get_json(path):
        with request(path) as response:
            return json.load(response)

    for path in ("/", "/historial", "/admin/recetas"):
        with request(path) as response:
            assert b"<html" in response.read()
    assert get_json("/api/v1/me")["username"] == "op_demo"
    recipes = get_json("/api/v1/recipes")["items"]
    assert any(r["recipe_id"] == "demo_prestamos" for r in recipes)
    uploads = {}
    for input_id, filename in (("ventas", "ventas_ok.xlsx"), ("turnos", "turnos_ok.xlsx")):
        boundary = uuid.uuid4().hex
        body = b""
        for key, value in (("recipe_id", "demo_prestamos"), ("input_id", input_id)):
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                 'Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n').encode()
        body += (package / "Ejemplos" / "demo_prestamos" / filename).read_bytes()
        body += f"\r\n--{boundary}--\r\n".encode()
        with request("/api/v1/uploads", body, f"multipart/form-data; boundary={boundary}") as response:
            upload = json.load(response)
        assert upload["validation"]["status"] in ("valid", "valid_with_warnings"), upload
        uploads[input_id] = upload["upload_id"]
    with request("/api/v1/executions", json.dumps({
        "recipe_id": "demo_prestamos", "recipe_version": 1,
        "uploads": uploads, "idempotency_key": str(uuid.uuid4()),
    }).encode()) as response:
        execution_id = json.load(response)["execution_id"]
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        execution = get_json(f"/api/v1/executions/{execution_id}")
        if execution["status"] not in ("queued", "running"):
            break
        time.sleep(0.2)
    assert execution["status"] in ("succeeded", "succeeded_with_warnings"), execution
    assert execution["artifacts"]
    for artifact in execution["artifacts"]:
        with (
            request(f"/api/v1/executions/{execution_id}/artifacts/{artifact['artifact_id']}") as response,
            zipfile.ZipFile(io.BytesIO(response.read())) as workbook,
        ):
            assert "xl/workbook.xml" in workbook.namelist()
    try:
        get_json("/api/v1/inexistente")
        raise AssertionError("Unknown API returned success")
    except HTTPError as e:
        assert e.code == 404
    print(f"PASS: startup, SPA routes, identity, catalog, uploads, execution {execution_id}, XLSX downloads, API 404")
    return execution_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--external", action="store_true", help="Attach to an already running launcher (Wine)")
    args = parser.parse_args()
    package, data = args.package.resolve(), args.data_dir.resolve()
    process = None
    if not args.external:
        process = subprocess.Popen([str(package / "PianoFlow.exe")], cwd=package,
                                   env={**os.environ, "PIANOFLOW_DESKTOP_DATA_DIR": str(data)})
    try:
        execution_id = check(package, data)
    finally:
        data.mkdir(parents=True, exist_ok=True)
        (data / "stop").touch()
        if process:
            assert process.wait(timeout=120) == 0
    if process:
        # Same portable EXE, second launch: migrations/seed remain idempotent,
        # the saved execution and custom data survive an application restart.
        process = subprocess.Popen([str(package / "PianoFlow.exe")], cwd=package,
                                   env={**os.environ, "PIANOFLOW_DESKTOP_DATA_DIR": str(data)})
        try:
            url = wait_port(data)
            with urlopen(Request(url + f"/api/v1/executions/{execution_id}",
                                 headers={"X-Dev-User": "op_demo"}), timeout=20) as response:
                assert json.load(response)["execution_id"] == execution_id
            print("PASS: saved execution survives restart")
        finally:
            (data / "stop").touch()
            assert process.wait(timeout=120) == 0


if __name__ == "__main__":
    main()
