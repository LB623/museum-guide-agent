"""Keep all automated tests isolated from saved credentials."""
import pytest

import backend
from backend import settings
from backend.key_store import KeyStore


@pytest.fixture(autouse=True)
def isolate_local_keys(monkeypatch, tmp_path):
    monkeypatch.delenv("NMC_DEMO", raising=False)
    monkeypatch.setattr(backend, "RUNTIME", tmp_path / "runtime")
    monkeypatch.setattr(settings, "store", KeyStore(tmp_path / "isolated-keys"))
