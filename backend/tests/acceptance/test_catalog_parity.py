"""Paridad ADR-0013: codigos del motor (app/core/messages.py) == tabla "Motor (issues)" del ADR."""
from __future__ import annotations

import re

from conftest import REPO, core  # noqa: F401  (importorskip)

ADR = REPO / "docs" / "decisions" / "ADR-0013-catalogo-unificado-de-mensajes.md"


def adr_motor_codes() -> set[str]:
    for line in ADR.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Motor"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            return {c.strip() for c in cells[1].split(",") if c.strip()}
    raise AssertionError("no se encontro la fila 'Motor' en ADR-0013")


def messages_keys() -> set[str]:
    from app.core import messages

    for attr in ("MESSAGES", "ISSUE_MESSAGES", "CATALOG", "ISSUES_CATALOG", "MENSAJES"):
        if hasattr(messages, attr):
            return {str(getattr(k, "value", k)) for k in getattr(messages, attr)}
    cands = [v for n, v in vars(messages).items() if isinstance(v, dict) and v and not n.startswith("_")
             and all(re.fullmatch(r"[A-Z][A-Z_]+", str(getattr(k, "value", k))) for k in v)]
    assert cands, "app/core/messages.py no expone un dict de codigos reconocible (MESSAGES/CATALOG/...)"
    return {str(getattr(k, "value", k)) for k in max(cands, key=len)}


def test_adr_table_parses():
    codes = adr_motor_codes()
    assert {"FILE_NOT_XLSX", "UNMATCHED_ROWS", "INPUT_MISSING"} <= codes


def test_messages_keys_equal_adr_motor_table():
    adr, msg = adr_motor_codes(), messages_keys()
    assert msg == adr, f"sobran en messages.py: {sorted(msg - adr)}; faltan: {sorted(adr - msg)}"


def test_issuecode_enum_covered_by_messages():
    """Todo IssueCode que el motor puede emitir debe tener texto (issues.xlsx), salvo los de API/worker."""
    from app.core import IssueCode

    api_owned = {"JOB_FAILED", "EXECUTION_EXPIRED"}  # ADR-0013: los emite la API, no el motor
    enum_codes = {str(c.value) for c in IssueCode} - api_owned
    missing = enum_codes - messages_keys()
    assert not missing, f"IssueCode sin mensaje en messages.py: {sorted(missing)}"
