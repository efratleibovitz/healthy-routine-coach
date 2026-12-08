import pytest

import API.harness as harness
from shared.store import Store


@pytest.fixture(autouse=True)
def quiet_and_fixed_time(monkeypatch):
    harness.VERBOSE = False
    monkeypatch.setenv("COACH_NOW", "2026-11-30T13:00")
    yield
    harness.EVENTS.clear()


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "data")
