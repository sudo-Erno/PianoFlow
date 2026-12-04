"""load_recipe: esquema + validación semántica. No lee archivos ni ejecuta nada."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from pydantic import TypeAdapter, ValidationError

from ..dataset import Schema
from ..excel.reader import input_schema
from ..operations.base import StepError
from .admin_messages import clean_echo, explain
from .errors import RecipeDefinitionError, RecipeErrorDetail
from .registry import ALLOWED_OPS, get_operation
from .schema import InputSpec, OutputSpec, Recipe, RecipeLimits, Step

_SHEET_OK = re.compile(r"^[^\[\]:*?/\\]+$")


_TAGS = ALLOWED_OPS | {"not_null", "unique", "row_count_equals", "sum_equals"}


def _path(loc: tuple[Any, ...]) -> str:
    out = ""
    prev: Any = None
    for index, p in enumerate(loc):
        # Solo omitir etiquetas de uniones discriminadas, nunca el campo real «normalize» de una columna.
        if isinstance(p, str) and isinstance(prev, int) and p in _TAGS and index >= 2 and loc[index - 2] in ("steps", "rules"):
            prev = p
            continue
        p = p if isinstance(p, int) else clean_echo(str(p))
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
        prev = p
    return out


_TYPE_WORDS = {
    "string_type": "un texto", "int_type": "un número entero", "int_parsing": "un número entero",
    "bool_type": "verdadero o falso", "list_type": "una lista", "dict_type": "un objeto",
    "model_type": "un objeto", "model_attributes_type": "un objeto", "none_required": "vacío",
    "int_from_float": "un número entero",
}


def _pydantic_one(e: Any) -> tuple[str, str]:
    t = e["type"]
    ctx = e.get("ctx") or {}
    if t == "extra_forbidden":
        return "unknown_field", "Campo no permitido."
    if t == "missing":
        return "missing_field", "Falta un campo obligatorio."
    if t in ("union_tag_invalid", "union_tag_not_found"):
        return "op_not_allowed", "Operación o regla no permitida."
    if t == "literal_error":
        return "invalid_value", f"Valor no permitido. Opciones válidas: {ctx.get('expected', '')}."
    if t in _TYPE_WORDS:
        return "invalid_value", f"Tipo de dato incorrecto: tiene que ser {_TYPE_WORDS[t]}."
    if t == "string_pattern_mismatch" and "\\x00" in str(ctx.get("pattern", "")):
        return "invalid_value", "El texto no puede tener caracteres de control (saltos de línea, tabulaciones u otros)."
    if t == "string_pattern_mismatch":
        return "invalid_value", "Formato inválido (usá minúsculas, números y guiones bajos, empezando con una letra)."
    if t == "string_too_long":
        return "invalid_value", f"El texto es demasiado largo (máximo {ctx.get('max_length')} caracteres)."
    if t == "string_too_short":
        return "invalid_value", f"El texto es demasiado corto (mínimo {ctx.get('min_length')} caracteres)."
    if t == "too_short":
        return "invalid_value", f"La lista necesita al menos {ctx.get('min_length')} elemento(s)."
    if t == "too_long":
        return "invalid_value", f"La lista admite como máximo {ctx.get('max_length')} elemento(s)."
    if t in ("greater_than_equal", "less_than_equal", "greater_than", "less_than"):
        return "invalid_value", "Número fuera del rango permitido."
    if t == "value_error":
        return "invalid_value", str(ctx.get("error", "Valor inválido.")).removeprefix("Value error, ")
    return "invalid_value", "Valor inválido."


def _pydantic_errors(exc: ValidationError) -> list[RecipeErrorDetail]:
    out = []
    for e in exc.errors():
        code, msg = _pydantic_one(e)
        out.append(RecipeErrorDetail(path=_path(tuple(e["loc"])), code=code, message=msg))
    return out


def _check_outputs(out: OutputSpec, schemas: Mapping[str, Schema | None], errors: list[RecipeErrorDetail]) -> None:
    names: set[str] = set()
    for i, sh in enumerate(out.sheets):
        p = f"outputs.sheets[{i}]"
        key = sh.sheet_name.casefold()
        if key in names:
            errors.append(RecipeErrorDetail(path=f"{p}.sheet_name", code="duplicate_sheet",
                                            message="Nombre de hoja repetido."))
        names.add(key)
        if sh.dataset not in schemas:
            errors.append(RecipeErrorDetail(path=f"{p}.dataset", code="unknown_dataset",
                                            message=f"El dataset «{sh.dataset}» no existe."))
            continue
        sch = schemas[sh.dataset]
        if sch is None:
            continue
        for j, c in enumerate(sh.sort_by or []):
            if c not in sch:
                errors.append(RecipeErrorDetail(path=f"{p}.sort_by[{j}]", code="unknown_column",
                                                message=f"La columna «{c}» no existe en «{sh.dataset}»."))
        for j, c in enumerate(sh.columns):
            if c.source not in sch:
                errors.append(RecipeErrorDetail(path=f"{p}.columns[{j}].source", code="unknown_column",
                                                message=f"La columna «{c.source}» no existe en «{sh.dataset}»."))
            elif c.normalize and sch[c.source].kind != "string":
                errors.append(RecipeErrorDetail(path=f"{p}.columns[{j}].normalize", code="type_mismatch",
                                                message=f"El posprocesamiento de «{c.header}» solo se aplica a columnas de texto o identificadores."))


def _refs(step: Any) -> list[tuple[str, str]]:
    """(path relativo, id de dataset) de todo lo que un step referencia."""
    out: list[tuple[str, str]] = []
    for a in ("input", "left", "right"):
        if hasattr(step, a):
            out.append((a, getattr(step, a)))
    for n, r in enumerate(getattr(step, "inputs", None) or []):
        out.append((f"inputs[{n}]", r))
    for n, rule in enumerate(getattr(step, "rules", None) or []):
        if hasattr(rule, "other_dataset"):
            out.append((f"rules[{n}].other_dataset", rule.other_dataset))
    return out


def _check_inputs_steps(
    inputs: list[InputSpec], steps: list[Any], limits: RecipeLimits | None, errors: list[RecipeErrorDetail]
) -> dict[str, Schema | None]:
    """Validación semántica de fuentes y pasos (no depende de outputs ni summary)."""
    # Ids únicos en un solo espacio de nombres
    seen: set[str] = set()
    for kind, items in (("inputs", [i.id for i in inputs]), ("steps", [s.id for s in steps])):
        for idx, ident in enumerate(items):
            if ident in seen:
                errors.append(RecipeErrorDetail(path=f"{kind}[{idx}].id", code="duplicate_id",
                                                message=f"El id «{ident}» está repetido."))
            seen.add(ident)
    for i, inp in enumerate(inputs):
        names = [c.name for c in inp.columns]
        if len(set(names)) != len(names):
            errors.append(RecipeErrorDetail(path=f"inputs[{i}].columns", code="duplicate_column",
                                            message="Nombres de columna repetidos."))
        mu = inp.multiple
        if mu is not None and mu.source_column is not None and mu.source_column in names:
            errors.append(RecipeErrorDetail(path=f"inputs[{i}].multiple.source_column", code="column_collision",
                                            message=f"La columna «{mu.source_column}» ya existe en la fuente."))
        if inp.period_column and not any(c.name == inp.period_column and c.type == "date" for c in inp.columns):
            errors.append(RecipeErrorDetail(path=f"inputs[{i}].period_column", code="type_mismatch",
                                            message="period_column debe ser una columna de tipo date."))
    if limits and limits.max_rows is not None and limits.max_rows > 200_000:
        errors.append(RecipeErrorDetail(path="limits.max_rows", code="limit_exceeded",
                                        message="limits.max_rows no puede superar el límite global."))

    if errors:
        return {}
    schemas: dict[str, Schema | None] = {i.id: input_schema(i) for i in inputs}
    defined: dict[str, Schema] = {k: v for k, v in schemas.items() if v is not None}
    step_pos = {st.id: n for n, st in enumerate(steps)}
    for i, step in enumerate(steps):
        op = get_operation(step.op)
        step_refs = _refs(step)
        forward = [(p, r) for p, r in step_refs if step_pos.get(r, -1) >= i]
        for p, r in forward:
            what = "a sí mismo" if r == step.id else "a un paso posterior"
            errors.append(RecipeErrorDetail(
                path=f"steps[{i}].{p}", code="forward_reference",
                message=f"El paso «{step.id}» hace referencia {what} («{r}»). Solo puede usar fuentes o pasos anteriores."))
        if forward:
            schemas[step.id] = None
            continue
        refs = [r for _, r in step_refs]
        if any(r in schemas and schemas[r] is None for r in refs):
            schemas[step.id] = None  # dependiente de un step ya inválido: no se reporta en cascada
            continue
        try:
            out = op.infer(step, defined)
        except StepError as e:
            errors.append(RecipeErrorDetail(path=f"steps[{i}]" + (f".{e.path}" if e.path else ""), code=e.code,
                                            message=e.message))
            schemas[step.id] = None
            continue
        schemas[step.id] = out
        defined[step.id] = out
    return schemas


def load_recipe(data: Mapping[str, Any]) -> Recipe:
    """Valida esquema y semántica. Raises RecipeDefinitionError con `.errors`."""
    errors: list[RecipeErrorDetail] = []
    steps_raw = data.get("steps") if isinstance(data, Mapping) else None
    if isinstance(steps_raw, list):
        for i, s in enumerate(steps_raw):
            op = s.get("op") if isinstance(s, Mapping) else None
            if op not in ALLOWED_OPS:
                errors.append(RecipeErrorDetail(path=f"steps[{i}].op", code="op_not_allowed",
                                                message="Operación no permitida (fuera de la allowlist)."))
    if errors:
        raise RecipeDefinitionError(explain(errors, data))
    try:
        recipe = Recipe.model_validate(dict(data))
    except ValidationError as exc:
        found = _pydantic_errors(exc)
        # Validación parcial: si fuentes y pasos son estructuralmente válidos, se validan también sus reglas
        # semánticas aunque falten o fallen outputs/summary, para devolver todos los errores juntos.
        if not any(e.path.split(".")[0].split("[")[0] in ("inputs", "steps", "limits") for e in found):
            try:
                inputs = TypeAdapter(list[InputSpec]).validate_python(data["inputs"])
                steps = TypeAdapter(list[Step]).validate_python(data["steps"])
                limits = RecipeLimits.model_validate(data["limits"]) if data.get("limits") else None
            except (ValidationError, KeyError, TypeError):
                raise RecipeDefinitionError(explain(found, data)) from None
            semantic: list[RecipeErrorDetail] = []
            _check_inputs_steps(inputs, list(steps), limits, semantic)
            found = [*found, *semantic]
        raise RecipeDefinitionError(explain(found, data)) from None

    n_before = len(errors)
    schemas = _check_inputs_steps(recipe.inputs, list(recipe.steps), recipe.limits, errors)
    if len(errors) > n_before and not schemas:
        raise RecipeDefinitionError(explain(errors, data))
    # outputs / summary
    _check_outputs(recipe.outputs, schemas, errors)
    s = recipe.summary
    joins_ids = {st.id for st in recipe.steps if st.op == "join"}
    for n, sid in enumerate(s.match_steps or []):
        if sid not in joins_ids:
            errors.append(RecipeErrorDetail(path=f"summary.match_steps[{n}]", code="unknown_dataset",
                                            message="match_steps debe listar pasos join."))
    if len(set(s.match_steps or [])) != len(s.match_steps or []):
        errors.append(RecipeErrorDetail(path="summary.match_steps", code="duplicate_id",
                                        message="match_steps repite un paso."))
    if s.processed_input not in {i.id for i in recipe.inputs}:
        errors.append(RecipeErrorDetail(path="summary.processed_input", code="unknown_dataset",
                                        message="processed_input debe ser una entrada."))
    if s.match_step is not None and not any(
        st.id == s.match_step and st.op == "join" for st in recipe.steps
    ):
        errors.append(RecipeErrorDetail(path="summary.match_step", code="unknown_dataset",
                                        message="match_step debe ser un paso join."))
    # validate: other_dataset debe estar definido antes (infer ya lo verifica con `defined`)
    if errors:
        raise RecipeDefinitionError(explain(errors, data))
    return recipe
