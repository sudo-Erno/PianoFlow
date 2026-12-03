"""ADR-0015: ciclo editable de recetas, pruebas de borradores, IDOR admin y entradas de varios archivos."""
from __future__ import annotations

import copy
import json
import uuid

from apihelpers import ADMIN, AUDITOR, FIX, OP, OTHER, RECIPES, REPO, wait_terminal

A = "/api/v1/admin/recipes"
ADMIN2 = {"X-Dev-User": "admin_otro_sector"}
CONS = REPO / "fixtures" / "synthetic" / "demo_consolidado"


def base_def(recipe_id="mi_prestamos", **over):
    d = json.loads((RECIPES / "demo_prestamos.json").read_text(encoding="utf-8"))
    d.update(recipe_id=recipe_id, version=77, sector="demo_seguros", display_name="Mi proceso (demo)")
    d.update(over)
    return d


def create(client, d=None, headers=ADMIN):
    r = client.post(A, headers=headers, json={"definition": d or base_def()})
    assert r.status_code == 201, r.text
    return r.json()


def put(client, key, v, d, sha, headers=ADMIN):
    return client.put(f"{A}/{key}/versions/{v}", json={"definition": d},
                      headers={**headers, "If-Match": f'"{sha}"'})


def up(client, key, version, name, input_id, headers=ADMIN, mode="test", folder=FIX):
    with open(folder / name, "rb") as f:
        return client.post("/api/v1/uploads", headers=headers,
                           data={"recipe_id": key, "recipe_version": version, "input_id": input_id,
                                 **({"mode": mode} if mode else {})},
                           files={"file": (name, f, "application/octet-stream")})


def run_test(client, key, version, headers=ADMIN):
    u1 = up(client, key, version, "ventas_ok.xlsx", "ventas", headers)
    u2 = up(client, key, version, "turnos_ok.xlsx", "turnos", headers)
    assert u1.status_code == 201 and u2.status_code == 201, (u1.text, u2.text)
    r = client.post("/api/v1/executions", headers=headers, json={
        "recipe_id": key, "recipe_version": version, "mode": "test", "idempotency_key": str(uuid.uuid4()),
        "uploads": {"ventas": u1.json()["upload_id"], "turnos": u2.json()["upload_id"]}})
    return r


def do_test(client, key, version):
    r = run_test(client, key, version)
    assert r.status_code == 202, r.text
    ex = wait_terminal(client, r.json()["execution_id"], ADMIN)
    assert ex["status"] in ("succeeded", "succeeded_with_warnings") and ex["is_test"] is True
    return ex


def operator_run(client, key, version):
    u = []
    for name, iid in (("ventas_ok.xlsx", "ventas"), ("turnos_ok.xlsx", "turnos")):
        with open(FIX / name, "rb") as f:
            r = client.post("/api/v1/uploads", headers=OP, data={"recipe_id": key, "input_id": iid},
                            files={"file": (name, f, "application/octet-stream")})
        assert r.status_code == 201, r.text
        u.append(r.json()["upload_id"])
    r = client.post("/api/v1/executions", headers=OP, json={
        "recipe_id": key, "recipe_version": version, "idempotency_key": str(uuid.uuid4()),
        "uploads": {"ventas": u[0], "turnos": u[1]}})
    assert r.status_code == 202, r.text
    return wait_terminal(client, r.json()["execution_id"], OP)


def test_full_lifecycle(client):
    v = create(client)
    sha1 = v["definition_sha256"]
    # el servidor fija versión y sector, y reescribe la definición guardada
    assert v["status"] == "draft" and v["version"] == 1 and v["definition"]["version"] == 1
    assert v["definition"]["sector"] == "demo_comercial" and v["validation"]["valid"] is True
    assert v["created_by"]["display_name"] == "Administrador Demo"

    # el operador no ve ni usa el borrador
    assert "mi_prestamos" not in {i["recipe_id"] for i in client.get("/api/v1/recipes", headers=OP).json()["items"]}
    assert client.get("/api/v1/recipes/mi_prestamos", headers=OP).status_code == 404
    assert up(client, "mi_prestamos", 1, "ventas_ok.xlsx", "ventas", OP, mode=None).status_code == 404
    assert up(client, "mi_prestamos", 1, "ventas_ok.xlsx", "ventas", AUDITOR, mode="test").status_code == 403

    # editar: If-Match obligatorio; conflicto con hash viejo; borrador inválido se acepta
    d2 = copy.deepcopy(v["definition"])
    d2["description"] = "Otra descripción"
    assert client.put(f"{A}/mi_prestamos/versions/1", headers=ADMIN, json={"definition": d2}).status_code == 422
    r = put(client, "mi_prestamos", 1, d2, "0" * 64)
    assert r.status_code == 409 and r.json()["error"]["code"] == "EDIT_CONFLICT"
    det = r.json()["error"]["details"][0]
    assert det["current_definition_sha256"] == sha1 and det["updated_by_display"] == "Administrador Demo"
    assert "definition" not in det
    r = put(client, "mi_prestamos", 1, d2, sha1)
    assert r.status_code == 200 and r.json()["definition_sha256"] != sha1
    sha2 = r.json()["definition_sha256"]
    assert r.headers["ETag"] == f'"{sha2}"'
    bad = copy.deepcopy(d2)
    bad["steps"][0]["left"] = "no_existe"
    r = put(client, "mi_prestamos", 1, bad, sha2)
    assert r.status_code == 200 and r.json()["validation"]["valid"] is False
    err = r.json()["validation"]["errors"][0]
    assert set(err) == {"path", "code", "message_es"} and "[" not in err["path"] and err["message_es"]
    sha_bad = r.json()["definition_sha256"]

    # probar/publicar exigen definición válida
    assert up(client, "mi_prestamos", 1, "ventas_ok.xlsx", "ventas").json()["error"]["code"] == "RECIPE_INVALID"
    r = client.post(f"{A}/mi_prestamos/versions/1/publish", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PUBLISH_REQUIREMENTS_NOT_MET"
    r = put(client, "mi_prestamos", 1, d2, sha_bad)
    assert r.json()["validation"]["valid"] is True
    sha3 = r.json()["definition_sha256"]

    # publicar sin prueba
    r = client.post(f"{A}/mi_prestamos/versions/1/publish", headers=ADMIN)
    assert r.status_code == 409
    assert {"field": "test_execution", "code": "TEST_REQUIRED"} in r.json()["error"]["details"]

    # prueba exitosa -> excluida de historiales; visible para admin con mode=test
    ex = do_test(client, "mi_prestamos", 1)
    assert client.get("/api/v1/executions", headers=ADMIN).json()["items"] == []
    assert client.get("/api/v1/executions", headers=OP).json()["items"] == []
    lst = client.get("/api/v1/executions?mode=test", headers=ADMIN).json()["items"]
    assert [i["execution_id"] for i in lst] == [ex["execution_id"]] and lst[0]["is_test"] is True
    assert client.get("/api/v1/executions?mode=test", headers=OP).json()["items"] == []  # ADR-0017: solo ve sus pruebas
    assert client.get(f"/api/v1/executions/{ex['execution_id']}", headers=AUDITOR).status_code == 404
    assert client.get(f"/api/v1/executions/{ex['execution_id']}", headers=OTHER).status_code == 404
    assert client.get(f"{A}/mi_prestamos/versions/1", headers=ADMIN).json()["can_publish"] is True

    # editar invalida la prueba (hash distinto) y las cargas anteriores
    d3 = copy.deepcopy(d2)
    d3["description"] = "Cambió de nuevo"
    r = put(client, "mi_prestamos", 1, d3, sha3)
    assert r.status_code == 200
    assert r.json()["can_publish"] is False and r.json()["last_test"]["matches_current_definition"] is False
    r = client.post(f"{A}/mi_prestamos/versions/1/publish", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PUBLISH_REQUIREMENTS_NOT_MET"
    do_test(client, "mi_prestamos", 1)

    # un auditor no puede publicar; el admin sí (el operador también: ADR-0017, ver test_operator_creates_tests_and_publishes)
    assert client.post(f"{A}/mi_prestamos/versions/1/publish", headers=AUDITOR).status_code == 403
    r = client.post(f"{A}/mi_prestamos/versions/1/publish", headers=ADMIN)
    assert r.status_code == 200 and r.json()["status"] == "published"
    assert client.post(f"{A}/mi_prestamos/versions/1/publish", headers=ADMIN).status_code == 200  # idempotente
    assert client.put(f"{A}/mi_prestamos/versions/1", headers={**ADMIN, "If-Match": "x"},
                      json={"definition": d3}).status_code == 409
    assert client.delete(f"{A}/mi_prestamos/versions/1", headers=ADMIN).status_code == 409

    # el operador lo ve y lo ejecuta
    assert "mi_prestamos" in {i["recipe_id"] for i in client.get("/api/v1/recipes", headers=OP).json()["items"]}
    old = operator_run(client, "mi_prestamos", 1)
    assert old["status"] in ("succeeded", "succeeded_with_warnings") and old["is_test"] is False

    # nueva versión: un único draft; publicar retira la anterior sin tocar ejecuciones viejas
    n = client.post(f"{A}/mi_prestamos/versions", headers=ADMIN)
    assert n.status_code == 201 and n.json()["version"] == 2 and n.json()["status"] == "draft"
    assert client.post(f"{A}/mi_prestamos/versions", headers=ADMIN).json()["error"]["code"] == "DRAFT_EXISTS"
    d4 = copy.deepcopy(n.json()["definition"])
    d4["description"] = "Versión 2"
    assert put(client, "mi_prestamos", 2, d4, n.json()["definition_sha256"]).status_code == 200
    # mientras el borrador existe, el operador sigue con la v1
    assert client.get("/api/v1/recipes/mi_prestamos", headers=OP).json()["version"] == 1
    do_test(client, "mi_prestamos", 2)
    assert client.post(f"{A}/mi_prestamos/versions/2/publish", headers=ADMIN).status_code == 200
    mine = next(i for i in client.get(A, headers=ADMIN).json()["items"] if i["recipe_id"] == "mi_prestamos")
    vers = {x["version"]: x["status"] for x in mine["versions"]}
    assert vers == {1: "retired", 2: "published"}
    assert client.get("/api/v1/recipes/mi_prestamos", headers=OP).json()["version"] == 2
    still = client.get(f"/api/v1/executions/{old['execution_id']}", headers=OP).json()
    assert still["recipe"]["version"] == 1
    # retirar la vigente
    assert client.post(f"{A}/mi_prestamos/versions/1/retire", headers=ADMIN).status_code == 200  # ya retirada
    assert client.post(f"{A}/mi_prestamos/versions/2/retire", headers=ADMIN).json()["status"] == "retired"
    assert client.get("/api/v1/recipes/mi_prestamos", headers=OP).status_code == 404


def test_stale_upload_rejected_after_edit(client):
    v = create(client, base_def("recipe_stale"))
    u1 = up(client, "recipe_stale", 1, "ventas_ok.xlsx", "ventas").json()["upload_id"]
    u2 = up(client, "recipe_stale", 1, "turnos_ok.xlsx", "turnos").json()["upload_id"]
    d = copy.deepcopy(v["definition"])
    d["description"] = "editado"
    assert put(client, "recipe_stale", 1, d, v["definition_sha256"]).status_code == 200
    r = client.post("/api/v1/executions", headers=ADMIN, json={
        "recipe_id": "recipe_stale", "recipe_version": 1, "mode": "test", "idempotency_key": str(uuid.uuid4()),
        "uploads": {"ventas": u1, "turnos": u2}})
    assert r.status_code == 409 and r.json()["error"]["code"] == "RECIPE_VERSION_MISMATCH"


def test_validate_endpoint_and_roles(client):
    r = client.post(f"{A}/validate", headers=ADMIN, json={"definition": base_def()})
    assert r.status_code == 200 and r.json() == {"valid": True, "errors": []}
    d = base_def()
    d["steps"][0]["right"] = "fantasma"
    r = client.post(f"{A}/validate", headers=ADMIN, json={"definition": d}).json()
    assert r["valid"] is False and r["errors"][0]["path"].startswith("steps.") and r["errors"][0]["message_es"]
    assert "Traceback" not in json.dumps(r) and "pydantic" not in json.dumps(r).lower()
    assert client.post(f"{A}/validate", headers=ADMIN, json={"definition": [1]}).json()["valid"] is False
    assert client.get(A, headers=AUDITOR).status_code == 403
    assert client.post(A, headers=AUDITOR, json={"definition": base_def()}).status_code == 403
    assert client.post(f"{A}/validate", headers=AUDITOR, json={"definition": base_def()}).status_code == 403
    # ADR-0017: el operador es autor de recetas de su sector.
    assert client.get(A, headers=OP).status_code == 200
    assert client.post(f"{A}/validate", headers=OP, json={"definition": base_def()}).json()["valid"] is True
    assert client.get(A).status_code == 401


def test_create_rules_and_discard(client):
    create(client)
    # recipe_id único global (también contra otro sector y recetas seed)
    r = client.post(A, headers=ADMIN, json={"definition": base_def()})
    assert r.status_code == 409 and r.json()["error"]["code"] == "RECIPE_ID_TAKEN"
    assert client.post(A, headers=ADMIN2, json={"definition": base_def()}).json()["error"]["code"] == "RECIPE_ID_TAKEN"
    assert client.post(A, headers=ADMIN, json={"definition": base_def("demo_prestamos")}).status_code == 409
    assert client.post(A, headers=ADMIN, json={"definition": base_def("A mal")}).json()["error"]["code"] == \
        "RECIPE_INVALID"
    # descartar es borrado lógico: binarios fuera, filas y recipe_id se conservan
    run_test(client, "mi_prestamos", 1)
    exid = client.get("/api/v1/executions?mode=test", headers=ADMIN).json()["items"][0]["execution_id"]
    wait_terminal(client, exid, ADMIN)
    st = client.app.state.runtime.storage
    files_before = [p for p in st.base.rglob("*") if p.is_file()]
    assert files_before
    assert client.delete(f"{A}/mi_prestamos/versions/1", headers=AUDITOR).status_code == 403
    assert client.delete(f"{A}/mi_prestamos/versions/1", headers=ADMIN).status_code == 204
    assert client.delete(f"{A}/mi_prestamos/versions/1", headers=ADMIN).status_code == 204  # idempotente
    assert [p for p in st.base.rglob("*") if p.is_file() and p.parent.name in ("uploads", "artifacts")] == []
    assert client.get(f"{A}/mi_prestamos/versions/1", headers=ADMIN).status_code == 404
    assert "mi_prestamos" not in {i["recipe_id"] for i in client.get(A, headers=ADMIN).json()["items"]}
    gone = client.get(f"/api/v1/executions/{exid}", headers=ADMIN).json()  # la fila sigue: la auditoría la referencia
    assert gone["status"] == "expired" and gone["artifacts"] == []
    assert client.post(A, headers=ADMIN, json={"definition": base_def()}).json()["error"]["code"] == "RECIPE_ID_TAKEN"
    assert client.post(f"{A}/mi_prestamos/versions", headers=ADMIN).status_code == 404
    assert up(client, "mi_prestamos", 1, "ventas_ok.xlsx", "ventas").status_code == 404
    from sqlalchemy import select

    from app.models import AuditEvent, RecipeVersion
    with client.app.state.runtime.session_factory() as db:
        assert db.scalar(select(RecipeVersion.status).where(RecipeVersion.version == 1,
                                                            RecipeVersion.definition_sha256.is_not(None),
                                                            RecipeVersion.source == "admin")) == "discarded"
        assert db.scalar(select(AuditEvent.id).where(AuditEvent.event_type == "recipe.draft_discarded"))
    # recetas seed: se pueden usar de base pero no se editan ni borran
    assert client.delete(f"{A}/demo_prestamos/versions/1", headers=ADMIN).status_code == 409
    seed = client.get(f"{A}/demo_prestamos/versions/1", headers=ADMIN).json()
    assert seed["status"] == "published" and seed["source"] == "seed"
    assert client.put(f"{A}/demo_prestamos/versions/1", headers={**ADMIN, "If-Match": seed["definition_sha256"]},
                      json={"definition": seed["definition"]}).status_code == 409
    nd = client.post(f"{A}/demo_prestamos/versions", headers=ADMIN, json={"from_version": 1})
    assert nd.status_code == 201 and nd.json()["version"] == 2 and nd.json()["status"] == "draft"


def test_idor_other_sector_admin(client):
    create(client)
    ex = do_test(client, "mi_prestamos", 1)
    calls = [
        ("get", f"{A}/mi_prestamos/versions/1", None), ("put", f"{A}/mi_prestamos/versions/1", {"definition": {}}),
        ("post", f"{A}/mi_prestamos/versions", None), ("delete", f"{A}/mi_prestamos/versions/1", None),
        ("post", f"{A}/mi_prestamos/versions/1/publish", None), ("post", f"{A}/mi_prestamos/versions/1/retire", None),
    ]
    for m, url, body in calls:
        kw = {"json": body} if body is not None else {}
        r = getattr(client, m)(url, headers={**ADMIN2, "If-Match": "x"}, **kw)
        assert r.status_code == 404, (m, url, r.status_code)
    assert client.get(A, headers=ADMIN2).json() == {"items": []}
    assert client.get(f"/api/v1/executions/{ex['execution_id']}", headers=ADMIN2).status_code == 404
    assert up(client, "mi_prestamos", 1, "ventas_ok.xlsx", "ventas", ADMIN2).status_code == 404
    # y su borrador sigue intacto
    assert client.get(f"{A}/mi_prestamos/versions/1", headers=ADMIN).status_code == 200


def test_test_mode_only_on_drafts(client):
    r = up(client, "demo_prestamos", 1, "ventas_ok.xlsx", "ventas", ADMIN, mode="test")
    assert r.status_code == 409 and r.json()["error"]["code"] == "RECIPE_VERSION_MISMATCH"
    r = client.post("/api/v1/executions", headers=AUDITOR, json={
        "recipe_id": "demo_prestamos", "recipe_version": 1, "mode": "test", "idempotency_key": str(uuid.uuid4()),
        "uploads": {"ventas": str(uuid.uuid4())}})
    assert r.status_code == 403


def mup(client, name, input_id="ventas", headers=OP):
    with open(CONS / name, "rb") as f:
        r = client.post("/api/v1/uploads", headers=headers, data={"recipe_id": "demo_consolidado", "input_id": input_id},
                        files={"file": (name, f, "application/octet-stream")})
    assert r.status_code == 201, r.text
    return r.json()["upload_id"]


def mexec(client, uploads, headers=OP):
    return client.post("/api/v1/executions", headers=headers, json={
        "recipe_id": "demo_consolidado", "recipe_version": 1, "idempotency_key": str(uuid.uuid4()),
        "uploads": uploads})


def test_multiple_inputs(client):
    det = client.get("/api/v1/recipes/demo_consolidado", headers=OP).json()
    mult = {i["input_id"]: i["multiple"] for i in det["inputs"]}
    assert mult["ventas"] == {"max_files": 10} and mult["turnos"] is None
    assert all(i["multiple"] is None for i in client.get("/api/v1/recipes/demo_prestamos",
                                                          headers=OP).json()["inputs"])
    parts = [mup(client, f"ventas_parte{n}.xlsx") for n in (1, 2, 3)]
    tur, suc = mup(client, "turnos.xlsx", "turnos"), mup(client, "sucursales.xlsx", "sucursales")
    # lista en entrada no múltiple
    r = mexec(client, {"ventas": parts, "turnos": [tur], "sucursales": suc})
    assert r.status_code == 422 and r.json()["error"]["details"][0] == {"field": "uploads.turnos",
                                                                        "code": "multiple_not_allowed"}
    # exceso de archivos
    r = mexec(client, {"ventas": [str(uuid.uuid4()) for _ in range(11)], "turnos": tur, "sucursales": suc})
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOO_MANY_FILES"
    assert r.json()["error"]["details"][0]["max_files"] == 10
    # repetido y lista vacía
    assert mexec(client, {"ventas": [parts[0], parts[0]], "turnos": tur, "sucursales": suc}).status_code == 422
    assert mexec(client, {"ventas": [], "turnos": tur, "sucursales": suc}).status_code == 422
    # ok, con orden preservado (alternado respecto del alta)
    order = [parts[2], parts[0], parts[1]]
    r = mexec(client, {"ventas": order, "turnos": tur, "sucursales": suc})
    assert r.status_code == 202, r.text
    ex = wait_terminal(client, r.json()["execution_id"], OP)
    assert ex["status"] in ("succeeded", "succeeded_with_warnings"), ex["issues"]
    vi = [i for i in ex["inputs"] if i["input_id"] == "ventas"]
    assert [i["position"] for i in vi] == [1, 2, 3] and [i["upload_id"] for i in vi] == order
    assert all(i["original_filename"].startswith("ventas_parte") for i in vi)
    assert ex["summary"]["processed"] == 15
    assert isinstance(ex["summary"].get("joins"), list) and ex["summary"]["joins"][0]["step_id"]
    # una sola carga en entrada múltiple (string) sigue valiendo
    r = mexec(client, {"ventas": parts[0], "turnos": tur, "sucursales": suc})
    assert r.status_code == 202


def test_publish_race_with_put_is_rejected(client, monkeypatch):
    """Una edición entre la verificación de requisitos y la publicación no puede publicar un hash no probado."""
    import pytest
    from sqlalchemy import update

    from app.models import RecipeVersion
    from app.services import admin_recipes as svc

    rt = client.app.state.runtime
    if rt.session_factory.kw["bind"].dialect.name != "sqlite":
        pytest.skip("en PostgreSQL FOR UPDATE bloquea la edición concurrente (se verifica aparte)")
    v = create(client, base_def("recipe_race"))
    do_test(client, "recipe_race", 1)
    real = svc._requirements

    def racing(db, rt_, user, rv):
        out = real(db, rt_, user, rv)
        d = {**rv.definition, "description": "colado"}
        with rt.session_factory() as other:  # otra sesión edita justo antes de publicar
            other.execute(update(RecipeVersion).where(RecipeVersion.id == rv.id)
                          .values(definition=d, definition_sha256=svc.canonical_sha256(d)))
            other.commit()
        return out

    monkeypatch.setattr(svc, "_requirements", racing)
    r = client.post(f"{A}/recipe_race/versions/1/publish", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PUBLISH_REQUIREMENTS_NOT_MET"
    assert r.json()["error"]["details"] == [{"field": "definition", "code": "DEFINITION_CHANGED"}]
    monkeypatch.undo()
    cur = client.get(f"{A}/recipe_race/versions/1", headers=ADMIN).json()
    assert cur["status"] == "draft" and cur["definition_sha256"] != v["definition_sha256"]


def test_discard_blocked_while_test_running(client):
    from sqlalchemy import update

    from app.models import Execution
    create(client, base_def("recipe_busy"))
    ex = do_test(client, "recipe_busy", 1)
    with client.app.state.runtime.session_factory() as db:
        db.execute(update(Execution).where(Execution.id == ex["execution_id"]).values(status="running"))
        db.commit()
    r = client.delete(f"{A}/recipe_busy/versions/1", headers=ADMIN)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TEST_IN_PROGRESS"


def test_admin_body_limits(client):
    deep = '{"definition": ' + "[" * 10_000 + "]" * 10_000 + "}"
    for method, url in (("post", A), ("post", f"{A}/validate"), ("put", f"{A}/x/versions/1")):
        r = getattr(client, method)(url, headers={**ADMIN, "Content-Type": "application/json", "If-Match": "x"},
                                    content=deep)
        assert r.status_code == 422 and r.json()["error"]["code"] == "RECIPE_INVALID", (url, r.status_code)
        assert r.json()["error"]["details"][0]["code"] == "limit_exceeded"
    # las cadenas con corchetes no cuentan como anidado
    ok = json.dumps({"definition": base_def(description="[" * 500)})
    assert client.post(f"{A}/validate", headers={**ADMIN, "Content-Type": "application/json"},
                       content=ok).status_code == 200
    big = json.dumps({"definition": base_def(description="x" * 600_000)})
    r = client.post(A, headers={**ADMIN, "Content-Type": "application/json"}, content=big)
    assert r.status_code == 413 and r.json()["error"]["code"] == "RECIPE_INVALID"
    assert client.post(A, headers={**OP, "Content-Type": "application/json"}, content=deep).status_code == 422


def test_execution_total_size_cap(client, monkeypatch):
    from app.settings import Settings
    ups = {"ventas": up(client, "demo_prestamos", 1, "ventas_ok.xlsx", "ventas", OP, mode=None).json()["upload_id"],
           "turnos": up(client, "demo_prestamos", 1, "turnos_ok.xlsx", "turnos", OP, mode=None).json()["upload_id"]}
    monkeypatch.setattr(Settings, "max_execution_bytes", property(lambda s: 100))
    r = client.post("/api/v1/executions", headers=OP, json={
        "recipe_id": "demo_prestamos", "recipe_version": 1, "idempotency_key": str(uuid.uuid4()), "uploads": ups})
    assert r.status_code == 413 and r.json()["error"]["code"] == "FILE_TOO_LARGE"
    d = r.json()["error"]["details"][0]
    assert d["code"] == "EXECUTION_TOO_LARGE" and d["limit_bytes"] == 100 and d["total_bytes"] > 100


def test_multiple_max_files_cannot_exceed_upload_quota(client):
    d = json.loads((RECIPES / "demo_consolidado.json").read_text(encoding="utf-8"))
    d["recipe_id"] = "consol_cuota"
    d["inputs"][0]["multiple"]["max_files"] = 50
    v = create(client, d)
    err = v["validation"]["errors"][0]
    assert v["validation"]["valid"] is False and err["path"] == "inputs.0.multiple.max_files"
    assert "20" in err["message_es"]
    assert client.post(f"{A}/validate", headers=ADMIN, json={"definition": d}).json()["valid"] is False
    r = client.post(f"{A}/consol_cuota/versions/1/publish", headers=ADMIN)
    assert r.status_code == 409 and {"field": "definition", "code": "DEFINITION_INVALID"} in r.json()["error"]["details"]
    with open(CONS / "ventas_parte1.xlsx", "rb") as f:
        r = client.post("/api/v1/uploads", headers=ADMIN, files={"file": ("a.xlsx", f)},
                        data={"recipe_id": "consol_cuota", "recipe_version": 1, "input_id": "ventas", "mode": "test"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "RECIPE_INVALID"


def test_core_recipe_cache_is_bounded(monkeypatch):
    from types import SimpleNamespace

    from app.services import catalog
    monkeypatch.setattr(catalog, "_CACHE_MAX", 2)
    catalog._cache.clear()
    d = base_def()
    for i in range(5):
        catalog.core_recipe(SimpleNamespace(id=str(i), definition_sha256="h", definition=d))
    assert len(catalog._cache) == 2
    catalog._cache.clear()


def test_operator_creates_tests_and_publishes(client):
    """ADR-0017: un operador crea, prueba y publica una receta; otro sector no la ve."""
    v = create(client, headers=OP)
    assert v["created_by"]["display_name"] == "Operadora Demo"
    r = run_test(client, "mi_prestamos", 1, OP)
    assert r.status_code == 202, r.text
    assert wait_terminal(client, r.json()["execution_id"], OP)["status"] in ("succeeded", "succeeded_with_warnings")
    sha = client.get(f"{A}/mi_prestamos/versions/1", headers=OP).json()["definition_sha256"]
    pub = client.post(f"{A}/mi_prestamos/versions/1/publish", headers={**OP, "If-Match": f'"{sha}"'})
    assert pub.status_code == 200, pub.text
    assert "mi_prestamos" in {i["recipe_id"] for i in client.get("/api/v1/recipes", headers=OP).json()["items"]}
    assert client.get(f"{A}/mi_prestamos/versions/1", headers=ADMIN2).status_code == 404
    assert client.get(A, headers=AUDITOR).status_code == 403
