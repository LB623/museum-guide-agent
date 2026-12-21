"""只用测试进程生成的随机值和 pytest 临时目录，不读取任何已配置的密钥。"""

from secrets import token_urlsafe
import sys

import pytest

from backend import key_store
from backend.key_store import KeyStore, KeyStoreError


windows = pytest.mark.skipif(sys.platform != "win32", reason="真实 DPAPI 用例需要 Windows")


@windows
def test_current_user_roundtrip_atomic_update_and_delete(tmp_path):
    directory = tmp_path / "密钥"
    store = KeyStore(directory)
    first, second, other = (token_urlsafe(36) for _ in range(3))
    store.set("chat", first)
    store.set("embedding", other)
    assert KeyStore(directory).get("chat") == first
    assert KeyStore(directory).get("embedding") == other
    store.set("chat", second)
    assert KeyStore(directory).get("chat") == second
    assert KeyStore(directory).get("embedding") == other
    assert len(list(directory.iterdir())) == 2
    for path in directory.iterdir():
        blob = path.read_bytes()
        assert blob and all(x.encode() not in blob for x in (first, second, other))
    store.delete("chat")
    store.delete("chat")
    assert store.get("chat") is None
    assert store.get("embedding") == other
    assert len(list(directory.iterdir())) == 1


@windows
def test_misplaced_or_damaged_blob_rejected(tmp_path):
    store = KeyStore(tmp_path)
    value = token_urlsafe(36)
    store.set("chat", value)
    blob = (tmp_path / "chat.dpapi").read_bytes()
    (tmp_path / "embedding.dpapi").write_bytes(blob)
    with pytest.raises(KeyStoreError):
        store.get("embedding")
    (tmp_path / "chat.dpapi").write_bytes(blob[:12])
    with pytest.raises(KeyStoreError) as error:
        store.get("chat")
    assert value not in str(error.value)


@windows
def test_failed_replace_preserves_previous_key_and_cleans_temp(tmp_path, monkeypatch):
    store = KeyStore(tmp_path)
    original, new = token_urlsafe(32), token_urlsafe(32)
    store.set("chat", original)

    def fail(source, dest):
        assert source.parent == dest.parent == tmp_path
        assert new.encode() not in source.read_bytes()
        raise PermissionError(new)

    monkeypatch.setattr(key_store.os, "replace", fail)
    with pytest.raises(KeyStoreError) as error:
        store.set("chat", new)
    assert new not in str(error.value)
    assert store.get("chat") == original
    assert len(list(tmp_path.iterdir())) == 1


def test_no_dpapi_no_plaintext_fallback(tmp_path, monkeypatch):
    directory = tmp_path / "keys"
    store = KeyStore(directory)
    key_store._functions.cache_clear()
    with monkeypatch.context() as patch:
        patch.setattr(key_store.sys, "platform", "linux")
        assert store.get("embedding") is None
        value = token_urlsafe(32)
        with pytest.raises(KeyStoreError, match="Windows DPAPI") as error:
            store.set("embedding", value)
        assert value not in str(error.value)
        assert not directory.exists()
        directory.mkdir()
        (directory / "chat.dpapi").write_bytes(b"damaged")
        with pytest.raises(KeyStoreError, match="Windows DPAPI"):
            store.get("chat")


def test_reject_unknown_services_and_bad_inputs(tmp_path):
    store = KeyStore(tmp_path)
    for service in ("../invalid", "CHAT", "unknown", ""):
        for method, args in ((store.set, ("value",)), (store.get, ()), (store.delete, ())):
            with pytest.raises(KeyStoreError):
                method(service, *args)
    for value in ("", "   ", "line\nbreak", "\x00", "k" * 4097):
        with pytest.raises(KeyStoreError):
            store.set("chat", value)
    assert list(tmp_path.iterdir()) == []
