"""Limpiezas de texto (allowlist cerrada, ADR-0016 §2). Funciones puras y deterministas.

No hay regex del usuario, `eval` ni expresiones: `remove_chars` y `replace` son literales. Las expresiones
regulares de este módulo son constantes internas.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_WS = re.compile(r"\s+")
_WORD = re.compile(r"\S+")
_NON_DIGIT = re.compile(r"[^0-9]")
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

# Nombre de cada limpieza en el asistente (ADR-0016 §2). Los mensajes para el administrador usan estos nombres.
UI_NAMES: dict[str, str] = {
    "trim": "Quitar espacios al inicio y al final",
    "collapse_whitespace": "Unificar espacios",
    "remove_spaces": "Quitar todos los espacios",
    "upper": "Todo en MAYÚSCULAS",
    "lower": "Todo en minúsculas",
    "capitalize": "Primera Letra En Mayúscula",
    "strip_accents": "Quitar acentos",
    "strip_leading_zeros": "Quitar ceros a la izquierda",
    "digits_only": "Dejar solo números",
    "alnum_only": "Dejar solo letras y números",
    "remove_chars": "Quitar caracteres",
    "replace": "Reemplazar texto",
    "pad_left": "Completar a la izquierda",
    "keep_left": "Quedarse con los primeros N caracteres",
    "keep_right": "Quedarse con los últimos N caracteres",
    "empty_as_null": "Tratar texto vacío como dato faltante",
}
# fn -> (parámetros obligatorios, parámetros opcionales)
_PARAMS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "remove_chars": (("chars",), ()),
    "replace": (("find", "with"), ()),
    "pad_left": (("length",), ("char",)),
    "keep_left": (("length",), ()),
    "keep_right": (("length",), ()),
}
_PARAM_UI = {"chars": "Caracteres a quitar", "find": "Texto a buscar", "with": "Reemplazar por",
             "length": "Cantidad de caracteres", "char": "Carácter de relleno"}


@dataclass(frozen=True)
class NormSpec:
    """Una limpieza ya validada. `char` de `pad_left` es None si no se indicó (se usa «0»)."""

    fn: str
    chars: str | None = None
    find: str | None = None
    with_: str | None = None
    length: int | None = None
    char: str | None = None

    def to_json(self) -> str | dict[str, Any]:
        d: dict[str, Any] = {}
        for key, val in (("chars", self.chars), ("find", self.find), ("with", self.with_),
                         ("length", self.length), ("char", self.char)):
            if val is not None:
                d[key] = val
        return {"fn": self.fn, **d} if d else self.fn


def _text(name: str, ui: str, v: Any, lo: int, hi: int, *, printable: bool) -> str:
    if not isinstance(v, str):
        raise ValueError(f"En la limpieza «{ui}», «{_PARAM_UI[name]}» tiene que ser un texto.")
    if not lo <= len(v) <= hi:
        rng = f"entre {lo} y {hi}" if lo else f"hasta {hi}"
        raise ValueError(f"En la limpieza «{ui}», «{_PARAM_UI[name]}» tiene que tener {rng} caracteres.")
    bad = (not v.isprintable()) if printable else bool(_CTRL.search(v))
    if bad:
        raise ValueError(f"En la limpieza «{ui}», «{_PARAM_UI[name]}» no puede tener caracteres de control.")
    return v


def parse_normalizer(raw: Any) -> NormSpec:
    """Valida una limpieza (string u objeto `{fn, ...}`). Raises ValueError con mensaje en español."""
    if isinstance(raw, NormSpec):
        return raw
    if isinstance(raw, str):
        fn, given = raw, {}
    elif isinstance(raw, Mapping) and isinstance(raw.get("fn"), str):
        fn, given = raw["fn"], {k: v for k, v in raw.items() if k != "fn"}
    else:
        raise ValueError("Cada limpieza tiene que ser un nombre o un objeto con el campo «fn».")
    if fn not in UI_NAMES:
        shown = " ".join(fn.split())[:60]
        raise ValueError(f"La limpieza «{shown}» no existe. Elegí una de las limpiezas disponibles.")
    ui = UI_NAMES[fn]
    required, optional = _PARAMS.get(fn, ((), ()))
    for k in given:
        if k not in (*required, *optional):
            if k not in _PARAM_UI:
                raise ValueError(f"La limpieza «{ui}» no admite ese parámetro.")
            raise ValueError(f"La limpieza «{ui}» no admite «{_PARAM_UI[k]}».")
    for k in required:
        if k not in given:
            raise ValueError(f"La limpieza «{ui}» necesita indicar «{_PARAM_UI[k]}».")
    out: dict[str, Any] = {}
    if fn == "remove_chars":
        out["chars"] = _text("chars", ui, given["chars"], 1, 20, printable=True)
    elif fn == "replace":
        out["find"] = _text("find", ui, given["find"], 1, 50, printable=False)
        out["with_"] = _text("with", ui, given["with"], 0, 50, printable=False)
    elif fn in ("pad_left", "keep_left", "keep_right"):
        n = given["length"]
        hi = 50 if fn == "pad_left" else 200
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= hi:
            raise ValueError(f"En la limpieza «{ui}», «{_PARAM_UI['length']}» tiene que ser un número entero "
                             f"entre 1 y {hi}.")
        out["length"] = n
        if fn == "pad_left" and "char" in given:
            out["char"] = _text("char", ui, given["char"], 1, 1, printable=True)
    return NormSpec(fn, **out)


def _strip_accents(v: str) -> str:
    """Quita marcas diacríticas (NFD) salvo la tilde de n/N (la ñ se conserva); devuelve NFC."""
    out: list[str] = []
    for c in unicodedata.normalize("NFD", v):
        if unicodedata.category(c) == "Mn" and not (c == "\u0303" and out and out[-1] in "nN"):
            continue
        out.append(c)
    return unicodedata.normalize("NFC", "".join(out))


def _strip_zeros(v: str) -> str:
    if not v:
        return v
    return v.lstrip("0") or "0"


def _cap_word(m: re.Match[str]) -> str:
    w = m.group(0)
    return w[:1].upper() + w[1:].lower()


def _alnum(v: str) -> str:
    return "".join(c for c in v if unicodedata.category(c)[0] in "LN")


_SIMPLE: dict[str, Callable[[str], str | None]] = {
    "trim": str.strip,
    "collapse_whitespace": lambda v: _WS.sub(" ", v),
    "remove_spaces": lambda v: _WS.sub("", v),
    "upper": str.upper,
    "lower": str.lower,
    "capitalize": lambda v: _WORD.sub(_cap_word, v),
    "strip_accents": _strip_accents,
    "strip_leading_zeros": _strip_zeros,
    "digits_only": lambda v: _NON_DIGIT.sub("", v),
    "alnum_only": _alnum,
    "empty_as_null": lambda v: None if v == "" else v,
}
NORMALIZER_NAMES = frozenset(UI_NAMES)


def _apply(spec: NormSpec, v: str) -> str | None:
    fn = spec.fn
    if fn in _SIMPLE:
        return _SIMPLE[fn](v)
    if fn == "remove_chars":
        return v.translate({ord(c): None for c in spec.chars or ""})
    if fn == "replace":
        return v.replace(spec.find or "", spec.with_ or "")
    n = spec.length or 0
    if fn == "pad_left":
        return v.rjust(n, spec.char or "0")
    if fn == "keep_left":
        return v[:n]
    return v[-n:]  # keep_right


def normalize_value(value: str | None, specs: Sequence[NormSpec | str]) -> str | None:
    """Aplica las limpiezas en orden. Un valor nulo sigue nulo."""
    for s in specs:
        if value is None:
            return None
        value = _apply(s if isinstance(s, NormSpec) else parse_normalizer(s), value)
    return value
