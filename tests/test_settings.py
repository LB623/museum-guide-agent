"""设置接口的离线集成测试。所有密钥均为测试值，存储和云端请求均隔离。"""

import json
import os
import sys
from functools import partial

import httpx
import pytest


pytestmark = pytest.mark.anyio
BASE = "/api/settings"
# 所有测试值有共同标记，便于对所有响应（包括校验失败）做泄漏检查。
MARK = "000000000000000000000000"
ENV_CHAT, ENV_EMBED, LOCAL_CHAT, LOCAL_EMBED, TEMP, REFUSED = (
    f"sk-{MARK}{n:08d}" for n in range(1, 7)
)
HOSTS = {"chat": "api.deepseek.com", "embedding": "dashscope.aliyuncs.com"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    # 只复制系统路径，不访问进程中任何真实 API 密钥，也不修改进程级环境变量。
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "SystemRoot", "WINDIR", "PATH", "TEMP", "TMP")
           if k in os.environ}
    env.update(PYTHON_DOTENV_DISABLED="1", DASHSCOPE_RETRIES="0", DEEPSEEK_RETRIES="0")
    monkeypatch.setattr(os, "environ", env)
    from backend import settings

    monkeypatch.setattr(settings, "store", settings.KeyStore(tmp_path))
    from backend import cloud

    monkeypatch.setattr(cloud, "_observed", {"embedding": None, "chat": None})
    return settings


@pytest.fixture
def calls(isolated, monkeypatch):
    from backend import cloud

    requests = []

    def handle(request):
        host = request.url.host
        auth = request.headers["authorization"]
        requests.append((host, auth))
        assert host in HOSTS.values()
        if auth == f"Bearer {REFUSED}":
            # 模拟上游错误正文中包含敏感请求内容。
            return httpx.Response(401, json={"error": {"message": auth}})
        if host == HOSTS["embedding"]:
            row = {"index": 0, "type": "vl", "embedding": [0.1] * cloud.DIMENSION}
            return httpx.Response(200, json={"output": {"embeddings": [row]}})
        chunk = {"model": cloud.CHAT_MODEL,
                 "choices": [{"delta": {"content": "OK"}, "finish_reason": "stop"}]}
        return httpx.Response(200, text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")

    factory = partial(httpx.AsyncClient, transport=httpx.MockTransport(handle), trust_env=False)
    monkeypatch.setattr(httpx, "AsyncClient", factory)
    return requests


@pytest.fixture
async def api(calls):
    from backend import main

    async def no_secrets(response):
        await response.aread()
        assert MARK not in response.text
        assert MARK not in str(response.headers)

    # ASGITransport 不进入 lifespan，因此不会启动本机的馆藏数据库或向量索引。
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=main.app),
        base_url="http://testserver",
        event_hooks={"response": [no_secrets]},
    ) as client:
        yield client


def check_status(response, chat, embedding):
    from backend import cloud

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "chat": {"source": chat, "model": cloud.CHAT_MODEL,
                 "has_environment": bool(os.getenv("DEEPSEEK_API_KEY"))},
        "embedding": {"source": embedding, "model": cloud.EMBED_MODEL,
                      "has_environment": bool(os.getenv("DASHSCOPE_API_KEY"))},
    }


def check_error(response):
    assert 400 <= response.status_code < 500 or response.status_code == 503
    assert response.json()["detail"]


async def probe(api, calls, service, expected, override=None):
    before = len(calls)
    payload = {"key": override} if override else {}
    response = await api.post(f"{BASE}/{service}/test", json=payload)
    assert response.status_code == 200 and response.json()["message"]
    assert calls[before:] == [(HOSTS[service], f"Bearer {expected}")]


@pytest.mark.skipif(sys.platform != "win32", reason="本地保存依赖 Windows DPAPI")
async def test_saved_keys_survive_restart_then_fall_back_independently(
    api, calls, tmp_path, isolated, monkeypatch
):
    from backend import cloud

    os.environ.update(DEEPSEEK_API_KEY=ENV_CHAT, DASHSCOPE_API_KEY=ENV_EMBED)
    check_status(await api.get(BASE), "env", "env")
    check_status(await api.put(f"{BASE}/chat", json={"key": LOCAL_CHAT}), "local", "env")
    check_status(await api.put(f"{BASE}/embedding", json={"key": LOCAL_EMBED}), "local", "local")
    assert not calls
    assert all(MARK.encode() not in p.read_bytes() for p in tmp_path.glob("*.dpapi"))
    monkeypatch.setattr(isolated, "store", isolated.KeyStore(tmp_path))
    check_status(await api.get(BASE), "local", "local")
    await probe(api, calls, "chat", LOCAL_CHAT)
    await probe(api, calls, "embedding", LOCAL_EMBED)

    check_status(await api.delete(f"{BASE}/chat"), "env", "local")
    await probe(api, calls, "chat", ENV_CHAT)
    await probe(api, calls, "embedding", LOCAL_EMBED)
    check_status(await api.delete(f"{BASE}/embedding"), "env", "env")
    await probe(api, calls, "embedding", ENV_EMBED)
    assert cloud.configured() == {"chat": True, "embedding": True}


@pytest.mark.parametrize("service", HOSTS)
async def test_temporary_key_only_applies_to_one_probe(api, calls, service, tmp_path):
    check_status(await api.get(BASE), "none", "none")
    check_error(await api.post(f"{BASE}/{service}/test", json={}))
    assert not calls
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    await probe(api, calls, service, TEMP, override=TEMP)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    check_status(await api.get(BASE), "none", "none")


@pytest.mark.skipif(sys.platform != "win32", reason="本地保存依赖 Windows DPAPI")
@pytest.mark.parametrize("service", HOSTS)
async def test_temporary_and_rejected_probes_do_not_replace_saved_key(api, calls, service):
    local = LOCAL_CHAT if service == "chat" else LOCAL_EMBED
    sources = ("local", "none") if service == "chat" else ("none", "local")
    check_status(await api.put(f"{BASE}/{service}", json={"key": local}), *sources)
    await probe(api, calls, service, TEMP, override=TEMP)
    check_error(await api.post(f"{BASE}/{service}/test", json={"key": REFUSED}))
    assert calls[-1] == (HOSTS[service], f"Bearer {REFUSED}")
    await probe(api, calls, service, local)
    check_status(await api.delete(f"{BASE}/{service}"), "none", "none")


async def test_corrupt_local_override_does_not_silently_use_environment(api, calls, tmp_path):
    from backend import cloud

    os.environ.update(DEEPSEEK_API_KEY=ENV_CHAT, DASHSCOPE_API_KEY=ENV_EMBED)
    (tmp_path / "embedding.dpapi").write_bytes(b"")
    check_status(await api.get(BASE), "env", "error")
    assert cloud.configured() == {"chat": True, "embedding": False}
    check_error(await api.post(f"{BASE}/embedding/test", json={}))
    assert not calls
    await probe(api, calls, "chat", ENV_CHAT)
    check_status(await api.delete(f"{BASE}/embedding"), "env", "env")
    await probe(api, calls, "embedding", ENV_EMBED)


@pytest.mark.parametrize("method, path", [("PUT", "/chat"), ("POST", "/embedding/test")])
async def test_invalid_key_or_malformed_body_never_echoes_input(api, calls, method, path):
    bodies = [
        json.dumps({"key": [TEMP]}),
        json.dumps({"key": TEMP + "\ninvalid"}),
        json.dumps({"key": TEMP, "other": TEMP}),
        json.dumps({"key": "1234567"}),
        json.dumps({"key": TEMP * 20}),
        json.dumps({"key": TEMP * 150}),
        '{"key":"' + TEMP,
        TEMP,
    ]
    for body in bodies:
        response = await api.request(method, BASE + path, content=body,
                                     headers={"content-type": "application/json"})
        check_error(response)
    assert not calls
    check_status(await api.get(BASE), "none", "none")


async def test_unknown_service_and_foreign_origin_do_not_change_settings(api, calls):
    for method, path in [("PUT", "/other"), ("POST", "/other/test"), ("DELETE", "/other")]:
        check_error(await api.request(method, BASE + path, json={"key": TEMP}))
    response = await api.put(f"{BASE}/chat", json={"key": TEMP},
                             headers={"origin": "https://example.org"})
    assert response.status_code == 403
    check_status(await api.get(BASE), "none", "none")
    assert not calls
