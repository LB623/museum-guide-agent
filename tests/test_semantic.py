"""Offline candidate policy and verified model installation. No live downloads."""
from hashlib import sha256
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from backend import semantic


@pytest.mark.parametrize("scores,status,keys,detail", [
    ([.12, .35, .13], "unmatched", [], None),
    ([.58, .55, .55], "unmatched", [], None),
    ([.51, .25, .18], "confirm", ["a"], None),
    ([.83, .86, .84], "confirm", ["a", "b"], None),
    ([.33, .92, .35], "confirm", ["a"], "ear"),
])
def test_suggestions_never_bypass_confirmation(scores, status, keys, detail):
    idx = semantic.SemanticIndex.__new__(semantic.SemanticIndex)
    idx.refs = [
        SimpleNamespace(artifact_id="a"), SimpleNamespace(artifact_id="a", id="ear", crop=None),
        SimpleNamespace(artifact_id="b"),
    ]
    idx.vectors = np.eye(len(scores))
    idx.feature = lambda _, **kwargs: np.array(scores)
    result, candidates, parts = idx.suggest(b"test")
    assert (result, candidates, parts.get("a")) == (status, keys, detail)


@pytest.mark.parametrize("centered,expected", [
    ([.75, .52], ["a"]), ([.54, .81], []), ([.65, .60], []),
])
def test_inner_view_must_agree_with_whole_and_clear_the_same_threshold(centered, expected):
    idx = semantic.SemanticIndex.__new__(semantic.SemanticIndex)
    idx.refs = [SimpleNamespace(artifact_id=k) for k in ("a", "b")]
    idx.vectors = np.eye(2)
    idx.feature = lambda _, center=False: np.array(centered if center else [.66, .59])
    assert idx.suggest(b"view") == ("confirm" if expected else "unmatched", expected,
                                   {k: None for k in expected})


def test_verified_install_never_overwrites_an_existing_file(monkeypatch):
    path = semantic.model_path()
    body = b"model-fixture"
    requests = []

    def fetch(method, url, **options):
        requests.append(url)
        return client.stream(method, url)

    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)))
    monkeypatch.setattr(httpx, "stream", fetch)
    with pytest.raises(ValueError):
        semantic.install()
    assert not path.exists() and not list(path.parent.iterdir())
    monkeypatch.setattr(semantic, "CHECKSUM", sha256(body).hexdigest())
    semantic.install()
    assert path.read_bytes() == body
    path.write_bytes(b"retained")
    with pytest.raises(ValueError):
        semantic.install()
    assert path.read_bytes() == b"retained"
    assert requests == [semantic.MODEL, semantic.MODEL]
    client.close()
