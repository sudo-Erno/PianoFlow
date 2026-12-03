"""Fixture `run` para tests del motor."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from core_helpers import CTX

from app import core


@pytest.fixture
def run(tmp_path):
    """run(recipe_dict, {input_id: path}) -> (RunResult, out_dir)."""
    counter = {"n": 0}

    def _run(data: dict, files: dict[str, Path], **kw: Any):
        counter["n"] += 1
        out = tmp_path / f"out{counter['n']}"
        out.mkdir()
        res = core.run_recipe(core.load_recipe(copy.deepcopy(data)), files, out, context=CTX, **kw)
        return res, out

    return _run
