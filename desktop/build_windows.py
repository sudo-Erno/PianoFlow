"""Build a self-contained Windows x64 ZIP from Linux or Windows (Python 3.12+)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
PYTHON_VERSION = "3.12.10"
PYTHON_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
ZIG_VERSION = "0.14.1"
LOCAL_ROOTS = (
    "fastapi", "uvicorn", "pydantic", "pydantic-settings", "sqlalchemy", "alembic",
    "python-multipart", "polars", "openpyxl", "defusedxml", "colorama", "tzdata",
)
EXAMPLES = {
    "demo_prestamos": ["ventas_ok.xlsx", "turnos_ok.xlsx"],
    "demo_referidos": ["referidos_ok.xlsx", "altas_ok.xlsx"],
    "demo_consolidado": ["ventas_parte1.xlsx", "ventas_parte2.xlsx", "ventas_parte3.xlsx", "sucursales.xlsx", "turnos.xlsx"],
    "estadisticas_consumo": ["cichero.xlsx", "sac.xlsx", "planilla_sucursales.xlsx"],
}


def fetch(url: str, dest: Path, sha256: str | None = None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() or (sha256 and hashlib.sha256(dest.read_bytes()).hexdigest() != sha256):
        print(f"Downloading {dest.name}", flush=True)
        tmp = dest.with_suffix(dest.suffix + ".partial")
        with urlopen(url, timeout=120) as response, tmp.open("wb") as out:
            shutil.copyfileobj(response, out)
        if sha256 and hashlib.sha256(tmp.read_bytes()).hexdigest() != sha256:
            raise RuntimeError(f"Checksum mismatch: {dest.name}")
        tmp.replace(dest)
    return dest


def compiler(cache: Path, explicit: str | None) -> list[str]:
    if explicit:
        return [explicit, "cc"]
    installed = shutil.which("zig")
    if installed:
        return [installed, "cc"]
    # Zig includes the Windows SDK/import libraries needed by this small launcher.
    system = {"Linux": "linux", "Windows": "windows", "Darwin": "macos"}[platform.system()]
    arch = {"x86_64": "x86_64", "AMD64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}[platform.machine()]
    with urlopen("https://ziglang.org/download/index.json", timeout=60) as response:
        release = json.load(response)[ZIG_VERSION][f"{arch}-{system}"]
    name = Path(urlparse(release["tarball"]).path).name
    archive = fetch(release["tarball"], cache / name, release["shasum"])
    folder = cache / name.removesuffix(".tar.xz").removesuffix(".zip")
    binary = folder / ("zig.exe" if system == "windows" else "zig")
    if not binary.exists():
        if name.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.extractall(cache)
        else:
            with tarfile.open(archive) as t:
                t.extractall(cache, filter="data")
    return [str(binary), "cc"]


def windows_wheel(package: dict) -> dict:
    for wheel in package.get("wheels", []):
        name = unquote(Path(urlparse(wheel["url"]).path).name)
        interpreter, abi, target = name[:-4].rsplit("-", 3)[-3:]
        if target not in ("any", "win_amd64"):
            continue
        interpreters = interpreter.split(".")
        if abi == "none" and any(tag in ("py3", "py312", "cp312") for tag in interpreters):
            return wheel
        if interpreter == "cp312" and abi == "cp312":
            return wheel
        if abi == "abi3" and interpreter.startswith("cp3") and int(interpreter[3:]) <= 12:
            return wheel
    raise RuntimeError(f"No Windows/Python 3.12 wheel in uv.lock for {package['name']}")


def install_packages(cache: Path, dest: Path) -> list[dict]:
    lock = tomllib.loads((ROOT / "backend" / "uv.lock").read_text())
    packages = {p["name"]: p for p in lock["package"]}
    selected = set()

    def visit(name: str):
        if name in selected:
            return
        selected.add(name)
        # Include the base dependency graph. Optional server/Redis/Postgres extras
        # are intentionally absent; the desktop uses SQLite, threads and h11.
        for dep in packages[name].get("dependencies", []):
            visit(dep["name"])

    for name in LOCAL_ROOTS:
        visit(name)
    manifest = []
    for name in sorted(selected):
        package = packages[name]
        wheel = windows_wheel(package)
        filename = unquote(Path(urlparse(wheel["url"]).path).name)
        path = fetch(wheel["url"], cache / "wheels" / filename, wheel["hash"].removeprefix("sha256:"))
        with zipfile.ZipFile(path) as z:
            for member in z.infolist():
                parts = Path(member.filename).parts
                if parts and parts[0].endswith(".data"):
                    if len(parts) > 2 and parts[1] in ("purelib", "platlib"):
                        target = dest.joinpath(*parts[2:])
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if not member.is_dir():
                            target.write_bytes(z.read(member))
                    continue
                z.extract(member, dest)
        manifest.append({"name": name, "version": package["version"], "wheel": filename, "sha256": wheel["hash"]})
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--cache", type=Path, default=ROOT / ".build" / "windows-cache")
    parser.add_argument("--zig", help="Path to an existing Zig compiler")
    args = parser.parse_args()
    cache, output = args.cache.resolve(), args.output.resolve()
    staging = ROOT / ".build" / "windows" / "PianoFlow"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("Node/npm is required on the build computer")
    if not (ROOT / "frontend" / "node_modules").exists():
        subprocess.run([npm, "ci"], cwd=ROOT / "frontend", check=True)
    env = {**os.environ, "VITE_DEV_AUTH": "true", "VITE_DEV_USER": "op_demo"}
    subprocess.run([npm, "run", "build", "--", "--outDir", str(staging / "web")],
                   cwd=ROOT / "frontend", env=env, check=True)
    archive = fetch(f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip",
                    cache / f"python-{PYTHON_VERSION}-embed-amd64.zip", PYTHON_SHA256)
    with zipfile.ZipFile(archive) as z:
        z.extractall(staging / "runtime")
    (staging / "runtime" / "python312._pth").write_text(
        "python312.zip\n.\n../packages\n../backend\n", encoding="ascii")
    manifest = install_packages(cache, staging / "packages")
    shutil.copytree(ROOT / "backend" / "app", staging / "backend" / "app",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "backend" / "migrations", staging / "backend" / "migrations",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(ROOT / "backend" / "alembic.ini", staging / "backend")
    shutil.copytree(ROOT / "recipes" / "examples", staging / "recipes" / "examples")
    for folder, names in EXAMPLES.items():
        target = staging / "Ejemplos" / folder
        target.mkdir(parents=True)
        for name in names:
            shutil.copy2(ROOT / "fixtures" / "synthetic" / folder / name, target / name)
    shutil.copy2(ROOT / "desktop" / "LEEME.txt", staging)
    (staging / "DEPENDENCIAS.json").write_text(json.dumps({
        "python": PYTHON_VERSION, "python_sha256": PYTHON_SHA256,
        "backend_lock_sha256": hashlib.sha256((ROOT / "backend" / "uv.lock").read_bytes()).hexdigest(),
        "packages": manifest,
    }, indent=2), encoding="utf-8")
    cc = compiler(cache, args.zig)
    subprocess.run([*cc, "-target", "x86_64-windows-gnu", "-municode", "-Wl,--subsystem,windows", "-Os", "-s",
                    "-Wall", "-Wextra", "-Werror", str(ROOT / "desktop" / "launcher.c"),
                    "-o", str(staging / "PianoFlow.exe"), "-luser32", "-lshell32", "-lole32"], check=True)
    output.mkdir(parents=True, exist_ok=True)
    zip_path = output / "PianoFlow-Windows-x64.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(staging.rglob("*")):
            if path.is_file():
                z.write(path, Path("PianoFlow") / path.relative_to(staging))
    checksum = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    zip_path.with_suffix(".zip.sha256").write_text(f"{checksum}  {zip_path.name}\n", encoding="ascii")
    print(f"\nCreated {zip_path} ({zip_path.stat().st_size / 1024**2:.1f} MiB)")


if __name__ == "__main__":
    main()
