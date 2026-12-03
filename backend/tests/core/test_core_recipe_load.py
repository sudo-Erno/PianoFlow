import copy

import pytest
from core_helpers import col, inp, load_example, recipe_dict

from app import core
from app.core.recipes.registry import OPERATIONS
from app.core.recipes.schema import Step


def _two_inputs():
    return [
        inp("aa", [col("k"), col("v", "decimal")]),
        inp("bb", [col("k"), col("w")]),
    ]


def _join(**over):
    s = {"id": "jj", "op": "join", "left": "aa", "right": "bb", "on": ["k"], "how": "left", "cardinality": "N:1",
         "on_unmatched": "report", "on_duplicate_key": "report"}
    s.update(over)
    return s


def errors_of(data):
    with pytest.raises(core.RecipeDefinitionError) as e:
        core.load_recipe(copy.deepcopy(data))
    return e.value.errors


@pytest.mark.parametrize("name", ["demo_prestamos", "demo_referidos"])
def test_examples_load(name):
    r = core.load_recipe(load_example(name))
    assert r.functional_validation.status == "pending"
    assert "PENDIENTE_VALIDACIÓN_FUNCIONAL" in r.functional_validation.note


def test_valid_join_loads():
    r = core.load_recipe(recipe_dict(_two_inputs(), [_join()], "jj", ["k", "w"]))
    assert r.steps[0].cardinality == "N:1"


def test_registry_covers_every_step_model():
    from typing import get_args

    models = {m.model_fields["op"].annotation.__args__[0] for m in get_args(get_args(Step)[0])}
    assert models == set(OPERATIONS) == set(core.ALLOWED_OPS)


def test_nn_cardinality_rejected():
    errs = errors_of(recipe_dict(_two_inputs(), [_join(cardinality="N:N")], "jj", ["k"]))
    assert any("cardinality" in e.path for e in errs)


@pytest.mark.parametrize("missing", ["cardinality", "on_unmatched", "on_duplicate_key", "how", "on"])
def test_join_requires_explicit_policies(missing):
    step = _join()
    del step[missing]
    errs = errors_of(recipe_dict(_two_inputs(), [step], "jj", ["k"]))
    assert any(e.code == "missing_field" and missing in e.path for e in errs)


@pytest.mark.parametrize("op", ["eval", "exec", "python", "sql", "script"])
def test_unknown_or_dangerous_op_rejected(op):
    errs = errors_of(recipe_dict(_two_inputs(), [{"id": "xx", "op": op, "input": "aa"}], "aa", ["k"]))
    assert errs[0].code == "op_not_allowed" and errs[0].path == "steps.0.op"


def test_free_expression_rejected():
    step = {"id": "cc", "op": "calculate", "input": "aa", "column": "x", "type": "decimal", "scale": 2,
            "expr": "__import__('os').system('x')"}
    assert errors_of(recipe_dict(_two_inputs(), [step], "cc", ["x"]))
    step["expr"] = {"op": "pow", "args": [{"column": "v"}, {"value": "2"}]}
    assert errors_of(recipe_dict(_two_inputs(), [step], "cc", ["x"]))


def test_unknown_field_rejected():
    data = recipe_dict(_two_inputs(), [_join()], "jj", ["k"])
    data["inputs"][0]["macro"] = "x"
    assert any(e.code == "unknown_field" for e in errors_of(data))


def test_unknown_column_and_dataset_references():
    errs = errors_of(recipe_dict(_two_inputs(), [_join(on=["zzz"])], "jj", ["k"]))
    assert errs[0].code == "unknown_column" and errs[0].path.startswith("steps.0")
    errs = errors_of(recipe_dict(_two_inputs(), [_join(right="nada")], "jj", ["k"]))
    assert errs[0].code == "unknown_dataset"


def test_forward_reference_rejected():
    steps = [{"id": "s1x", "op": "select", "input": "s2x", "columns": ["k"]},
             {"id": "s2x", "op": "select", "input": "aa", "columns": ["k"]}]
    e = errors_of(recipe_dict(_two_inputs(), steps, "s2x", ["k"]))[0]
    assert e.code == "forward_reference" and e.path == "steps.0.input"
    self_ref = [{"id": "s1x", "op": "select", "input": "s1x", "columns": ["k"]}]
    assert errors_of(recipe_dict(_two_inputs(), self_ref, "s1x", ["k"]))[0].code == "forward_reference"


def test_duplicate_ids_and_column_collision():
    steps = [{"id": "aa", "op": "select", "input": "aa", "columns": ["k"]}]
    assert any(e.code == "duplicate_id" for e in errors_of(recipe_dict(_two_inputs(), steps, "aa", ["k"])))
    ins = [inp("aa", [col("k"), col("w")]), inp("bb", [col("k"), col("w")])]
    assert errors_of(recipe_dict(ins, [_join()], "jj", ["k"]))[0].code == "column_collision"


def test_type_mismatch_key_and_aggregate():
    ins = [inp("aa", [col("k", "integer")]), inp("bb", [col("k")])]
    assert errors_of(recipe_dict(ins, [_join()], "jj", ["k"]))[0].code == "type_mismatch"
    agg = {"id": "gg", "op": "aggregate", "input": "bb", "group_by": [],
           "measures": [{"fn": "sum", "field": "w", "as": "t"}]}
    assert errors_of(recipe_dict(_two_inputs(), [agg], "gg", ["t"]))[0].code == "type_mismatch"


def test_bad_output_reference_and_summary():
    data = recipe_dict(_two_inputs(), [_join()], "jj", ["no_existe"])
    assert any(e.code == "unknown_column" and e.path.startswith("outputs") for e in errors_of(data))
    data = recipe_dict(_two_inputs(), [_join()], "jj", ["k"], match_step="aa")
    assert any(e.path == "summary.match_step" for e in errors_of(data))


def test_decimal_requires_scale_and_calculate_depth():
    data = recipe_dict(_two_inputs(), [_join()], "jj", ["k"])
    del data["inputs"][0]["columns"][1]["scale"]
    assert errors_of(data)
    e = {"column": "v"}
    for _ in range(6):
        e = {"op": "add", "args": [e, {"value": "1"}]}
    step = {"id": "cc", "op": "calculate", "input": "aa", "column": "x", "type": "decimal", "scale": 2, "expr": e}
    assert errors_of(recipe_dict(_two_inputs(), [step], "cc", ["x"]))[0].code == "expr_too_deep"


def test_rounding_is_mandatory():
    data = recipe_dict(_two_inputs(), [_join()], "jj", ["k"])
    del data["numeric"]
    assert any("numeric" in e.path for e in errors_of(data))
