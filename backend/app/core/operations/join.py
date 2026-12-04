"""join: claves y cardinalidad explícitas; nada se descarta ni multiplica en silencio.

Semántica (recipe-spec §5.5, ADR-0013):
- Claves con algún componente nulo (o texto vacío) no emparejan -> EMPTY_KEY_VALUES.
- Claves repetidas en un lado que debe ser único: `error` -> CARDINALITY_VIOLATION
  (blocking); `report` -> esas filas no se usan para emparejar y se reportan como
  DUPLICATE_KEYS (count = filas afectadas, params.distinct_keys).
- Filas izquierdas sin pareja -> UNMATCHED_ROWS (warning/blocking según on_unmatched).
"""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

from ..dataset import ROW_COL, Dataset, Schema, polars_dtype
from ..issues import Issue, IssueCode, IssueDetail, Severity
from ..normalizers import normalize_value
from ..recipes.schema import JoinStep
from ..types import JoinStats
from .base import OpContext, Operation, StepError, StepOutput, first_row, require_dataset, row_details

_L, _R = "__lidx", "__ridx"


def _right_cols(step: JoinStep, rs: Schema) -> list[str]:
    if step.right_columns is not None:
        return list(step.right_columns)
    rk = set(step.right_keys)
    return [c for c in rs if c not in rk]


def infer(step: JoinStep, schemas: Mapping[str, Schema]) -> Schema:
    ls = require_dataset(schemas, step.left, "left")
    rs = require_dataset(schemas, step.right, "right")
    lk, rk = step.left_keys, step.right_keys
    if len(set(lk)) != len(lk) or len(set(rk)) != len(rk):
        raise StepError("duplicate_column", "Hay claves repetidas en las claves del cruce.", "on")
    for i, k in enumerate(step.on):
        if k.left not in ls:
            raise StepError("unknown_column", f"La clave «{k.left}» no existe en «{step.left}».", f"on[{i}]" if k.left == k.right else f"on[{i}].left")
        if k.right not in rs:
            raise StepError("unknown_column", f"La clave «{k.right}» no existe en «{step.right}».", f"on[{i}]" if k.left == k.right else f"on[{i}].right")
        if ls[k.left] != rs[k.right]:
            raise StepError("type_mismatch",
                            f"Las claves «{k.left}» y «{k.right}» tienen tipos distintos; solo se pueden cruzar "
                            "columnas del mismo tipo.", f"on[{i}].right")
        if k.compare and ls[k.left].kind != "string":
            raise StepError("type_mismatch",
                            f"«Limpiar solo para comparar» solo aplica a columnas de texto («{k.left}»).",
                            f"on[{i}].compare")
    rcols = _right_cols(step, rs)
    out: Schema = dict(ls)
    for i, c in enumerate(rcols):
        if c not in rs:
            raise StepError("unknown_column", f"La columna «{c}» no existe en «{step.right}».", f"right_columns[{i}]")
        if c in out:
            raise StepError("column_collision", f"La columna «{c}» existe en ambos lados; renombrala antes.",
                            f"right_columns[{i}]")
        out[c] = rs[c]
    return out


def _empty_mask(kcols: list[str], strs: list[bool]) -> pl.Expr:
    parts = []
    for k, is_str in zip(kcols, strs, strict=True):
        e = pl.col(k).is_null()
        if is_str:
            e = e | (pl.col(k) == "")
        parts.append(e)
    return pl.any_horizontal(parts)


def _with_cmp_keys(df: pl.DataFrame, cols: list[str], step: JoinStep) -> tuple[pl.DataFrame, list[str]]:
    """Agrega las columnas `__k{i}` con la clave comparada (los originales quedan intactos)."""
    names = [f"__k{i}" for i in range(len(cols))]
    exprs = []
    for n, c, key in zip(names, cols, step.on, strict=True):
        if key.compare:
            vals = [normalize_value(v, key.compare) for v in df[c].to_list()]
            exprs.append(pl.Series(n, vals, dtype=pl.String()))
        else:
            exprs.append(pl.col(c).alias(n))
    return df.with_columns(exprs), names


def _dup_groups(df: pl.DataFrame, keys: list[str]) -> tuple[pl.DataFrame, int]:
    """Filas con clave repetida (df ya sin claves vacías) y nº de claves distintas."""
    if df.height == 0:
        return df, 0
    marked = df.with_columns(pl.len().over(keys).alias("__n"))
    dups = marked.filter(pl.col("__n") > 1).drop("__n")
    return dups, dups.select(keys).unique().height


def run(step: JoinStep, ctx: OpContext) -> StepOutput:
    left, right = ctx.datasets[step.left], ctx.datasets[step.right]
    # Un resumen (aggregate) no tiene número de fila de origen: se completa con nulo para poder cruzarlo.
    left, right = (d if ROW_COL in d.df.columns else
                   Dataset(d.df.with_columns(pl.lit(None, dtype=pl.Int64).alias(ROW_COL)), d.schema, d.origin)
                   for d in (left, right))
    keys = step.left_keys
    out_schema = infer(step, {step.left: left.schema, step.right: right.schema})
    rcols = _right_cols(step, right.schema)
    issues: list[Issue] = []
    details: list[IssueDetail] = []
    keycol = ", ".join(keys)
    cap = ctx.detail_cap
    unm_sev = Severity.WARNING if step.on_unmatched == "report" else Severity.BLOCKING

    ldf, lk = _with_cmp_keys(left.df.with_row_index(_L), step.left_keys, step)
    rdf, rk = _with_cmp_keys(right.df.with_row_index(_R), step.right_keys, step)
    strs = [left.schema[c].kind == "string" for c in step.left_keys]
    l_empty = ldf.filter(_empty_mask(lk, strs))
    r_empty = rdf.filter(_empty_mask(rk, strs))
    lm = ldf.filter(~_empty_mask(lk, strs))
    rm = rdf.filter(~_empty_mask(rk, strs))

    if l_empty.height:
        issues.append(Issue(code=IssueCode.EMPTY_KEY_VALUES, severity=unm_sev, step_id=step.id, column=keycol,
                            row_ref=first_row(l_empty), count=l_empty.height, params={"side": "left", "keys": keys}))
        details += row_details(IssueCode.EMPTY_KEY_VALUES, unm_sev, l_empty, left.origin, step.id, cap, keycol, "null_key")
    if r_empty.height:
        issues.append(Issue(code=IssueCode.EMPTY_KEY_VALUES, severity=Severity.INFO, step_id=step.id, column=keycol,
                            row_ref=first_row(r_empty), count=r_empty.height, params={"side": "right", "keys": keys}))
        details += row_details(IssueCode.EMPTY_KEY_VALUES, Severity.INFO, r_empty, right.origin, step.id, cap, keycol,
                               "null_key")

    left_unique = step.cardinality in ("1:1", "1:N")
    right_unique = step.cardinality in ("1:1", "N:1")
    dup_total = 0
    violation = False
    l_dup = lm.clear()
    r_dup = rm.clear()
    for side, unique, df, ds, kc in (("left", left_unique, lm, left, lk), ("right", right_unique, rm, right, rk)):
        if not unique:
            continue
        dups, distinct = _dup_groups(df, kc)
        if dups.height == 0:
            continue
        dup_total += dups.height
        if step.on_duplicate_key == "error":
            violation = True
            issues.append(Issue(code=IssueCode.CARDINALITY_VIOLATION, severity=Severity.BLOCKING, step_id=step.id,
                                column=keycol, row_ref=first_row(dups), count=dups.height,
                                params={"expected": step.cardinality, "side": side, "distinct_keys": distinct}))
            details += row_details(IssueCode.CARDINALITY_VIOLATION, Severity.BLOCKING, dups, ds.origin, step.id, cap,
                                   keycol, "duplicate_key")
        else:
            issues.append(Issue(code=IssueCode.DUPLICATE_KEYS, severity=Severity.WARNING, step_id=step.id,
                                column=keycol, row_ref=first_row(dups), count=dups.height,
                                params={"keys": keys, "side": side, "distinct_keys": distinct}))
            details += row_details(IssueCode.DUPLICATE_KEYS, Severity.WARNING, dups, ds.origin, step.id, cap, keycol,
                                   "duplicate_key")
        if side == "left":
            l_dup = dups
        else:
            r_dup = dups

    if violation:
        empty = pl.DataFrame({c: pl.Series(c, [], dtype=polars_dtype(t)) for c, t in out_schema.items()}).with_columns(
            pl.lit(None, dtype=pl.Int64).alias(ROW_COL) if ROW_COL not in out_schema else pl.col(ROW_COL)
        )
        stats = JoinStats(left_rows=left.height, right_rows=right.height, output_rows=0, matched_left_rows=0,
                          unmatched_left_rows=left.height, unmatched_right_rows=right.height,
                          null_key_rows=l_empty.height + r_empty.height, duplicate_key_rows=dup_total)
        return StepOutput(Dataset(empty, out_schema, left.origin), issues, details, stats, duplicates=dup_total)

    # Filas matcheables: sin clave vacía y sin duplicados en el lado único.
    l_dup_idx = set(l_dup[_L].to_list()) if l_dup.height else set()
    lmatch = lm.filter(~pl.col(_L).is_in(list(l_dup_idx))) if l_dup_idx else lm
    r_dup_idx = set(r_dup[_R].to_list()) if r_dup.height else set()
    rmatch = rm.filter(~pl.col(_R).is_in(list(r_dup_idx))) if r_dup_idx else rm

    # Ambos lados usan los mismos nombres `__k{i}`; la clave derecha original solo viaja si está en right_columns.
    rsel = rmatch.select([*lk, _R, *rcols])
    joined = lmatch.join(rsel, on=lk, how="inner")
    matched_l_idx = set(joined[_L].to_list())
    matched_r_idx = set(joined[_R].to_list())

    # Izquierda sin pareja (excluye vacías, que ya se informaron).
    l_unmatched = lm.filter(~pl.col(_L).is_in(list(matched_l_idx))) if matched_l_idx else lm
    if r_dup.height:
        dup_keys = r_dup.select(rk).unique()
        by_dup = l_unmatched.join(dup_keys, on=lk, how="semi")
    else:
        by_dup = l_unmatched.clear()
    by_left_dup = l_unmatched.filter(pl.col(_L).is_in(list(l_dup_idx))) if l_dup_idx else l_unmatched.clear()
    dup_reason_idx = set(by_dup[_L].to_list()) | set(by_left_dup[_L].to_list())
    plain = l_unmatched.filter(~pl.col(_L).is_in(list(dup_reason_idx))) if dup_reason_idx else l_unmatched
    dup_caused = l_unmatched.filter(pl.col(_L).is_in(list(dup_reason_idx))) if dup_reason_idx else l_unmatched.clear()

    if plain.height:
        issues.append(Issue(code=IssueCode.UNMATCHED_ROWS, severity=unm_sev, step_id=step.id, column=keycol,
                            row_ref=first_row(plain), count=plain.height, params={"side": "left"}))
        details += row_details(IssueCode.UNMATCHED_ROWS, unm_sev, plain, left.origin, step.id, cap, keycol, "no_match")
    if dup_caused.height:
        issues.append(Issue(code=IssueCode.UNMATCHED_ROWS, severity=unm_sev, step_id=step.id, column=keycol,
                            row_ref=first_row(dup_caused), count=dup_caused.height,
                            params={"side": "left", "reason": "duplicate_key"}))
        details += row_details(IssueCode.UNMATCHED_ROWS, unm_sev, dup_caused, left.origin, step.id, cap, keycol,
                               "duplicate_key")
    r_unmatched = rmatch.filter(~pl.col(_R).is_in(list(matched_r_idx))) if matched_r_idx else rmatch
    if r_unmatched.height:
        issues.append(Issue(code=IssueCode.UNMATCHED_ROWS, severity=Severity.INFO, step_id=step.id, column=keycol,
                            row_ref=first_row(r_unmatched), count=r_unmatched.height, params={"side": "right"}))
        details += row_details(IssueCode.UNMATCHED_ROWS, Severity.INFO, r_unmatched, right.origin, step.id, cap, keycol,
                               "no_match_right")

    # Armado de la salida
    cols = [ROW_COL, *left.schema, *rcols]
    out = joined.select([_L, _R, ROW_COL, *left.schema, *rcols])
    if step.how == "left":
        kept_left = ldf.filter(~pl.col(_L).is_in(list(matched_l_idx))) if matched_l_idx else ldf
        pad = kept_left.with_columns(
            [pl.lit(None, dtype=polars_dtype(right.schema[c])).alias(c) for c in rcols]
            + [pl.lit(None, dtype=pl.UInt32).alias(_R)]
        ).select([_L, _R, ROW_COL, *left.schema, *rcols])
        out = pl.concat([out.with_columns(pl.col(_R).cast(pl.UInt32)), pad], how="vertical")
    out = out.sort([_L, _R], nulls_last=True).select(cols)
    # La comparación usa claves temporales. Solo esta opción conserva su limpieza en la salida del cruce.
    for key in step.on:
        if not key.apply_to_result:
            continue
        for col in [key.left, *([key.right] if key.right in rcols else [])]:
            before = out[col].to_list()
            values = [None if (v := normalize_value(b, key.compare or [])) == "" else v for b in before]
            emptied = sum(b not in (None, "") and v is None for b, v in zip(before, values, strict=True))
            if emptied:
                issues.append(Issue(code=IssueCode.INVALID_VALUES, severity=Severity.INFO, step_id=step.id,
                                    column=col, count=emptied, params={"reason": "emptied_by_normalize"}))
            out = out.with_columns(pl.Series(col, values, dtype=pl.String()))

    matched_left = len(matched_l_idx)
    unmatched_left = left.height - matched_left
    stats = JoinStats(left_rows=left.height, right_rows=right.height, output_rows=out.height,
                      matched_left_rows=matched_left, unmatched_left_rows=unmatched_left,
                      unmatched_right_rows=r_unmatched.height, null_key_rows=l_empty.height + r_empty.height,
                      duplicate_key_rows=dup_total)

    # Invariantes de filas (protección ante bugs / expansión inesperada)
    expected: int | None
    if step.how == "inner":
        expected = len(matched_l_idx) if right_unique else None
    else:
        expected = left.height if right_unique else None
    bad = (expected is not None and out.height != expected) or (
        step.how == "left" and out.height < left.height
    )
    if bad:
        issues.append(Issue(code=IssueCode.CARDINALITY_VIOLATION, severity=Severity.BLOCKING, step_id=step.id,
                            params={"expected": step.cardinality, "side": "output"}))
    return StepOutput(Dataset(out, out_schema, left.origin), issues, details, stats, duplicates=dup_total)


OPERATION = Operation("join", JoinStep, infer, run)
