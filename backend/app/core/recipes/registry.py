"""Registro (allowlist) de operaciones. Agregar una operación = registrarla acá + tests."""

from __future__ import annotations

from ..operations import (
    aggregate,
    calculate,
    constant,
    deduplicate,
    fill_null,
    filter,
    join,
    normalize,
    rename,
    select,
    union,
    validate,
)
from ..operations.base import Operation

OPERATIONS: dict[str, Operation] = {
    m.OPERATION.name: m.OPERATION
    for m in (select, rename, normalize, filter, join, union, aggregate, deduplicate, calculate, constant, fill_null, validate)
}
ALLOWED_OPS = frozenset(OPERATIONS)


def get_operation(name: str) -> Operation:
    try:
        return OPERATIONS[name]
    except KeyError:
        raise KeyError(f"Operación no permitida: {name}") from None
