"""Keep all automated tests isolated from saved credentials."""
import pytest

from backend import settings
from backend.key_store import KeyStore


@pytest.fixture(autouse=True)
def isolate_local_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "store", KeyStore(tmp_path / "isolated-keys"))
