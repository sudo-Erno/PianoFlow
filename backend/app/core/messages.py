"""Texto en español para `issues.xlsx` (ADR-0013 §5). Sin datos de celdas.

El catálogo del operador vive en el frontend; este mapa mínimo solo evita depender
de él para el Excel de inconsistencias. Claves = códigos que emite el motor.
"""

from __future__ import annotations

from collections.abc import Mapping

from .issues import Issue, Severity

SEVERITY_LABELS = {
    Severity.INFO: "Informativo",
    Severity.WARNING: "Advertencia",
    Severity.BLOCKING: "Bloqueante",
}

MESSAGES: dict[str, str] = {
    "FILE_NOT_XLSX": "El archivo{where} no es un Excel .xlsx válido ({reason}). Subí la exportación en formato .xlsx.",
    "FILE_TOO_LARGE": "El archivo{where} supera el límite permitido ({reason}). Revisá que sea la exportación correcta.",
    "FILE_CORRUPT": "No se pudo leer el archivo{where}: parece dañado. Volvé a exportarlo y subilo de nuevo.",
    "FILE_HAS_MACROS": "El archivo{where} contiene macros y no se admite. Guardalo como .xlsx sin macros.",
    "TOO_MANY_SHEETS": "El archivo{where} tiene demasiadas hojas ({actual}; máximo {limit}).",
    "TOO_MANY_ROWS": "El archivo{where} supera el máximo de {limit} {kind}. Revisá que sea la exportación correcta.",
    "TOO_MANY_FILES": "Se cargaron {actual} archivos{where} y el máximo permitido es {limit}. Quitá los que sobren.",
    "SHEET_NOT_FOUND": "No se encontró la hoja esperada «{expected}» en el archivo{where}.",
    "HEADER_NOT_FOUND": "No se encontraron los títulos esperados en la fila {header_row} del archivo{where}.",
    "MISSING_COLUMNS": "Faltan columnas en el archivo{where}: {columns}.",
    "EMPTY_FILE": "El archivo{where} no tiene filas de datos.",
    "INVALID_VALUES": "Hay {valores} no válido{plural_s} en la columna «{column}»{where} ({reason}).",
    "INPUT_MISSING": "Falta cargar el archivo{where}.",
    "EMPTY_KEY_VALUES": "Hay {filas} con la clave vacía ({keys}){where}; no se pudieron emparejar.",
    "DUPLICATE_KEYS": "Hay {filas} con clave repetida ({keys}){where}. No se usaron para el cruce o se eliminaron según la receta.",
    "UNMATCHED_ROWS": "Hay {registros} sin coincidencia{where}{side_text}. Revisalos en la hoja Detalle.",
    "CARDINALITY_VIOLATION": "El cruce{where} encontró claves repetidas donde debían ser únicas (relación {expected}).",
    "ROWS_EXCLUDED": "Se {excluyo} {filas}{where}: {reason}.",
    "CONTROL_MISMATCH": "Un control de la receta no coincide{where}: esperado {expected}, obtenido {actual}.",
}

_REASONS = {
    "extension": "extensión no admitida",
    "not_zip": "no es un archivo comprimido de Excel",
    "encrypted": "está cifrado o es un formato antiguo",
    "not_spreadsheet": "no es una planilla de cálculo",
    "bytes": "tamaño del archivo",
    "uncompressed": "tamaño descomprimido",
    "compression_ratio": "compresión sospechosa",
    "zip_entries": "demasiados componentes internos",
    "zip_entry": "componente interno demasiado grande",
    "type": "tipo de dato incorrecto",
    "scale_exceeded": "más decimales de los permitidos",
    "ambiguous_date": "fecha ambigua",
    "null_not_allowed": "celda vacía no permitida",
    "formula_without_value": "fórmula sin valor guardado",
    "division_by_zero": "división por cero",
    "nulls_ignored_in_sum": "celdas vacías ignoradas en la suma",
    "emptied_by_normalize": "la limpieza dejó el valor vacío",
    "null_key": "clave vacía",
    "duplicate_key": "clave repetida",
    "no_match": "no se encontró pareja en la otra fuente",
    "no_match_right": "no la usa ninguna fila de la fuente principal",
}

# Texto de «Motivo» (hoja Detalle) cuando la fila no trae un motivo específico.
DEFAULT_DETAIL_REASON = {
    "UNMATCHED_ROWS": "Sin coincidencia en la otra fuente",
    "EMPTY_KEY_VALUES": "Clave vacía: no se pudo emparejar",
    "DUPLICATE_KEYS": "Clave repetida",
    "CARDINALITY_VIOLATION": "Clave repetida donde debía ser única",
    "INVALID_VALUES": "Valor no válido",
    "ROWS_EXCLUDED": "Fila excluida",
    "CONTROL_MISMATCH": "El control de la receta no coincide",
}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def describe_detail_reason(code: str, reason: object) -> str:
    return reason_text(reason) if reason else DEFAULT_DETAIL_REASON.get(code, "Observación")


def reason_text(reason: object) -> str:
    return _REASONS.get(str(reason), str(reason))


def describe_issue(issue: Issue, labels: Mapping[str, str] | None = None) -> str:
    """Descripción en español de un issue agregado."""
    labels = labels or {}
    p = issue.params
    if issue.code.value == "INVALID_VALUES" and p.get("phase") == "output" and p.get("reason") == "emptied_by_normalize":
        empty = _plural(issue.count, "celda vacía", "celdas vacías")
        return (f"El posprocesamiento dejó {empty} en la columna «{issue.column or ''}» "
                f"de la hoja «{p.get('sheet', '')}». Revisá las reglas de esa columna en Salidas.")
    where = ""
    if issue.input_id:
        where = f" «{labels.get(issue.input_id, issue.input_id)}»"
    elif issue.step_id:
        where = f" (paso «{labels.get(issue.step_id, issue.step_id)}»)"
    if issue.file_index and issue.input_id:
        where += f" (archivo n.º {issue.file_index})"
    side = p.get("side")
    side_text = {"left": "", "right": " en el segundo archivo (informativo)"}.get(str(side), "")
    reason = p.get("reason")
    if issue.code.value == "UNMATCHED_ROWS" and reason == "duplicate_key":
        side_text += " por clave repetida en la otra fuente"
    values: dict[str, object] = {
        "where": where,
        "count": issue.count,
        "valores": _plural(issue.count, "valor", "valores"),
        "plural_s": "" if issue.count == 1 else "s",
        "filas": _plural(issue.count, "fila", "filas"),
        "registros": _plural(issue.count, "registro", "registros"),
        "excluyo": "excluyó" if issue.count == 1 else "excluyeron",
        "column": issue.column or "",
        "reason": reason_text(reason) if reason is not None else "",
        "side_text": side_text,
        "limit": p.get("limit", ""),
        "actual": p.get("actual", ""),
        "kind": "columnas" if p.get("kind") == "columns" else "filas",
        "expected": _join(p.get("expected", "")),
        "header_row": p.get("header_row", ""),
        "keys": _join(p.get("keys", issue.column or "")),
        "columns": _join(p.get("columns", "")),
    }
    if issue.code.value == "CONTROL_MISMATCH" and "difference" in p:
        values["actual"] = f"diferencia {p['difference']}"
        values["expected"] = "diferencia dentro de la tolerancia"
    if issue.code.value == "FILE_TOO_LARGE":
        values["reason"] = reason_text(p.get("reason", ""))
    template = MESSAGES.get(issue.code.value)
    if template is None:
        return f"Observación {issue.code.value}."
    return template.format(**values)


def _join(v: object) -> str:
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return str(v)
