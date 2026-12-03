from __future__ import annotations

import pytest
from apihelpers import make_settings
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), raise_server_exceptions=False) as c:
        yield c


def pytest_configure(config):
    config.addinivalue_line("markers", "postgres: requiere PostgreSQL real (PIANOFLOW_TEST_PG_URL)")
