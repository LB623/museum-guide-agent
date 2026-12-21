"""Resolve credentials per request for both the web app and the index builder."""
import os

from . import RUNTIME
from .key_store import KeyStore, KeyStoreError

store = KeyStore(RUNTIME / "keys")
ENV = {"chat": "DEEPSEEK", "embedding": "DASHSCOPE"}


def environment_key(service: str) -> str:
    return os.getenv(ENV[service] + "_API_KEY", "").strip()


def key_for(service: str) -> str:
    # Never fall back silently if a local override exists but cannot be decrypted.
    return store.get(service) or environment_key(service)


def source(service: str) -> str:
    try:
        if store.get(service):
            return "local"
    except KeyStoreError:
        return "error"
    return "env" if environment_key(service) else "none"
