"""Mensajes en español (es-AR) para el administrador al validar una receta (ADR-0015 §2).

Convierte cada `RecipeErrorDetail` en un texto sin jerga de pydantic y que nombra los pasos y fuentes por su
`label` cuando existe (si no, por su id). No lee archivos ni ejecuta nada.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .errors import RecipeDefinitionError, RecipeErrorDetail

# Explicación genérica por código; se antepone el contexto (paso, fuente, salida) cuando se conoce.
CODE_HINTS: dict[str, str] = {
    "unknown_field": "Ese campo no existe en el contrato de recetas. Revisá el nombre o quitalo.",
    "missing_field": "Completá ese dato para poder guardar la receta.",
    "op_not_allowed": "Solo se admiten estos tipos de paso: seleccionar, renombrar, normalizar, filtrar, cruzar, "
                      "apilar, resumir, quitar duplicados, calcular y validar.",
    "invalid_value": "Corregí el valor indicado.",
    "duplicate_id": "Los identificadores deben ser únicos en toda la receta.",
    "duplicate_column": "Hay nombres de columna repetidos.",
    "duplicate_sheet": "Cada hoja de salida necesita un nombre distinto.",
    "type_mismatch": "Los tipos de columna no coinciden con lo que necesita este paso.",
    "limit_exceeded": "Se superó un límite global del sistema.",
    "unknown_dataset": "Solo se pueden usar fuentes o pasos que estén definidos en la receta.",
    "unknown_column": "La columna no existe en el dato de entrada de este paso.",
    "column_collision": "Dos columnas quedarían con el mismo nombre; renombrá una antes.",
    "missing_scale": "Falta indicar la cantidad de decimales (scale).",
    "expr_too_deep": "La fórmula es demasiado anidada; simplificala.",
    "forward_reference": "Un paso solo puede usar fuentes o pasos que estén antes en la lista.",
    "too_many_errors": "Se muestran solo los primeros 100 errores.",
    "union_schema_mismatch": "Para apilar, todos los datos deben tener las mismas columnas con el mismo tipo.",
}

# Nombres que ve el administrador en el asistente para cada campo de la receta (nunca el nombre JSON crudo).
FIELD_LABELS: dict[str, str] = {
    "schema_version": "Versión del contrato", "recipe_id": "Identificador de la receta", "version": "Versión",
    "display_name": "Nombre del proceso", "description": "Descripción", "sector": "Sector",
    "functional_validation": "Validación funcional", "status": "Estado de la validación", "note": "Nota",
    "numeric": "Política numérica", "rounding": "Redondeo", "limits": "Límites", "max_rows": "Máximo de filas",
    "inputs": "Fuentes", "steps": "Combinaciones", "outputs": "Salidas", "summary": "Resumen de resultados",
    "id": "Identificador", "label": "Nombre visible", "help": "Ayuda para el operador",
    "example_filename": "Ejemplo de nombre de archivo", "required": "Obligatoria", "formats": "Formatos admitidos",
    "sheet": "Hoja del archivo", "header_row": "Fila de los títulos", "period_column": "Columna del período",
    "columns": "Columnas", "multiple": "Acepta varios archivos", "max_files": "Máximo de archivos",
    "source_column": "Columna de origen", "name": "Nombre de la columna", "header": "Título de la columna",
    "type": "Tipo de dato", "allow_null": "Admite vacíos", "on_invalid": "Si el valor no es válido",
    "normalize": "Normalizaciones", "scale": "Decimales", "decimal_separator": "Separador decimal",
    "thousands_separator": "Separador de miles", "date_formats": "Formatos de fecha",
    "op": "Tipo de paso", "input": "Dato de entrada", "left": "Fuente principal", "right": "Fuente a cruzar",
    "on": "Claves del cruce", "how": "Qué hacer con las filas sin pareja", "cardinality": "Relación esperada",
    "on_unmatched": "Si no hay coincidencia", "on_duplicate_key": "Si hay claves repetidas",
    "right_columns": "Columnas a traer", "group_by": "Agrupar por", "measures": "Cálculos del resumen",
    "fn": "Función", "field": "Columna", "as": "Nombre del resultado", "keys": "Claves", "keep": "Fila a conservar",
    "report": "Cómo informar", "mapping": "Equivalencias de nombres", "conditions": "Condiciones", "match": "Criterio",
    "reason": "Motivo de exclusión", "severity": "Gravedad", "rules": "Controles", "expr": "Fórmula",
    "column": "Columna", "replace": "Reemplazar columna", "value": "Valor", "values": "Valores",
    "tolerance": "Tolerancia", "other_dataset": "Dato de comparación", "other_column": "Columna de comparación",
    "file_basename": "Nombre del archivo de salida", "null_label": "Texto para valores vacíos",
    "sheets": "Hojas de salida", "sheet_name": "Nombre de la hoja", "dataset": "Dato a mostrar",
    "source": "Columna de origen", "number_format": "Formato numérico", "sort_by": "Ordenar por",
    "processed_input": "Fuente procesada", "match_steps": "Cruces informados", "match_step": "Cruce informado",
    "into": "Guardar en una columna nueva", "compare": "Limpiar solo para comparar",
    "args": "Argumentos", "decimals": "Decimales", "mode": "Modo de redondeo",
}
_NO_REPLACE = {"sector", "version", "name", "type", "mode", "note", "report", "keep", "match", "on", "id", "op",
               "as", "how", "fn", "field", "column", "value", "values", "source", "label", "input", "left", "right"}
_RAW_TOKEN = re.compile(r"`?\b([a-z]+(?:_[a-z]+)*)\b`?")
MAX_ERRORS = 100
MAX_ECHO = 60
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def clean_echo(text: str) -> str:
    """Texto del usuario que se repite en un mensaje: sin caracteres de control y de hasta 60 caracteres."""
    t = " ".join(_CTRL.sub(" ", text).split())
    return t if len(t) <= MAX_ECHO else t[: MAX_ECHO - 1] + "…"


_NAMED = re.compile(r"«([^»]*)»")
_STEP_PATH = re.compile(r"^steps\[(\d+)\]")
_INPUT_PATH = re.compile(r"^inputs\[(\d+)\]")
_OUT_PATH = re.compile(r"^outputs\.sheets\[(\d+)\]")


def _labels(data: Mapping[str, Any]) -> tuple[dict[str, str], list[Any], list[Any]]:
    inputs = data.get("inputs") if isinstance(data.get("inputs"), list) else []
    steps = data.get("steps") if isinstance(data.get("steps"), list) else []
    names: dict[str, str] = {}
    headers: dict[str, str] = {}
    for it in [*inputs, *steps]:
        if isinstance(it, Mapping) and isinstance(it.get("id"), str):
            lab = it.get("label")
            names[it["id"]] = clean_echo(lab) if isinstance(lab, str) and lab.strip() else it["id"]
    for it in inputs:  # encabezado legible de columnas (si el mismo nombre tiene encabezados distintos, no se usa)
        for c in (it.get("columns") or []) if isinstance(it, Mapping) and isinstance(it.get("columns"), list) else []:
            ok = isinstance(c, Mapping) and isinstance(c.get("name"), str) and isinstance(c.get("header"), str)
            if ok and headers.setdefault(c["name"], clean_echo(c["header"])) != clean_echo(c["header"]):
                headers[c["name"]] = c["name"]
    for k, v in headers.items():
        names.setdefault(k, v)
    return names, inputs, steps


def _context(path: str, inputs: list[Any], steps: list[Any], names: Mapping[str, str], data: Mapping[str, Any]) -> str:
    def pick(items: list[Any], idx: int) -> str | None:
        if idx < len(items) and isinstance(items[idx], Mapping) and isinstance(items[idx].get("id"), str):
            return names.get(items[idx]["id"])
        return None

    if m := _STEP_PATH.match(path):
        n = pick(steps, int(m.group(1)))
        return f"En el paso «{n}»: " if n else "En un paso de la receta: "
    if m := _INPUT_PATH.match(path):
        n = pick(inputs, int(m.group(1)))
        return f"En la fuente «{n}»: " if n else "En una fuente: "
    if m := _OUT_PATH.match(path):
        sheets = (data.get("outputs") or {}).get("sheets") if isinstance(data.get("outputs"), Mapping) else None
        if isinstance(sheets, list) and int(m.group(1)) < len(sheets) and isinstance(sheets[int(m.group(1))], Mapping):
            sn = sheets[int(m.group(1))].get("sheet_name")
            if isinstance(sn, str):
                return f"En la hoja de salida «{clean_echo(sn)}»: "
        return "En una hoja de salida: "
    if path.startswith("summary"):
        return "En el resumen de resultados: "
    if path.startswith("outputs"):
        return "En las salidas: "
    return ""


_PAIR_SIDE = re.compile(r"\.on\[\d+\]\.(left|right)$")


def _field_name(path: str) -> str:
    if m := _PAIR_SIDE.search(path):
        return "Columna de la fuente principal" if m.group(1) == "left" else "Columna de la fuente a cruzar"
    last = re.sub(r"\[\d+\]", "", path.rsplit(".", 1)[-1]) if path else ""
    return FIELD_LABELS.get(last) or ("un campo de la receta" if last else "")


def ui_names(text: str) -> str:
    """Reemplaza nombres JSON de campos (fuera de « ») por los del asistente."""
    parts = re.split(r"(«[^»]*»)", text)
    for n, part in enumerate(parts):
        if part.startswith("«"):
            continue
        parts[n] = _RAW_TOKEN.sub(
            lambda m: f"«{FIELD_LABELS[m.group(1)]}»" if m.group(1) in FIELD_LABELS and m.group(1) not in _NO_REPLACE
            and ("_" in m.group(1) or len(m.group(1)) >= 5) else m.group(0), part)
    return "".join(parts)


def dotted(path: str) -> str:
    """`steps[2].on[0]` -> `steps.2.on.0` (formato de path del contrato, índices base 0)."""
    return re.sub(r"\[(\d+)\]", r".\1", path)


def explain(errors: list[RecipeErrorDetail], data: Mapping[str, Any]) -> list[RecipeErrorDetail]:
    """Devuelve los mismos errores con `message_es` completo (ids reemplazados por labels)."""
    extra = max(len(errors) - MAX_ERRORS, 0)
    errors = errors[:MAX_ERRORS]  # se corta ANTES de generar los textos
    if not isinstance(data, Mapping):
        return [e.model_copy(update={"message_es": clean_echo(e.message)}) for e in errors]
    names, inputs, steps = _labels(data)
    out = []
    for e in errors:
        text = _NAMED.sub(lambda m: f"«{names.get(m.group(1)) or clean_echo(m.group(1))}»", e.message)
        field = _field_name(e.path)
        raw_key = clean_echo(re.sub(r"\[\d+\]", "", e.path.rsplit(".", 1)[-1])) if e.path else ""
        if e.code in ("missing_field", "unknown_field", "invalid_value", "op_not_allowed") and field:
            text = f"«{field}»: {text[0].lower() + text[1:]}" if e.code != "missing_field" else (
                f"Falta el campo «{field}»."
            )
        if e.code == "unknown_field" and field:
            text = f"El campo «{raw_key}» no está permitido."  # eco del campo que escribió el administrador
        hint = CODE_HINTS.get(e.code, "")
        msg = f"{_context(e.path, inputs, steps, names, data)}{ui_names(text)}"
        if hint and e.code not in ("invalid_value", "unknown_column") and hint not in msg:
            msg = f"{msg} {hint}"
        out.append(e.model_copy(update={"message_es": msg, "path": dotted(e.path)}))
    if extra:
        out.append(RecipeErrorDetail(path="", code="too_many_errors", message=f"y {extra} errores más",
                                     message_es=f"y {extra} errores más. Corregí los anteriores y volvé a validar."))
    return out


def explain_recipe_errors(data: Mapping[str, Any]) -> list[dict[str, str]]:
    """Valida `data` y devuelve [{path, code, message_es}] (lista vacía si es válida)."""
    from .loader import load_recipe  # evita import circular

    try:
        load_recipe(data)
    except RecipeDefinitionError as exc:
        return [{"path": e.path, "code": e.code, "message_es": e.message_es or e.message} for e in exc.errors]
    return []
