"""离线的云接口契约测试。请求被 MockTransport 拦截，不读取真实密钥。"""

import asyncio
import json
from functools import partial

import httpx
import pytest

from backend import cloud


@pytest.fixture(autouse=True)
def transport(monkeypatch):
    calls = []
    replies = []

    def handler(request):
        calls.append(request)
        assert replies, "发生了预期之外的网络调用"
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def skip_backoff(_seconds):
        pass

    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-only")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    for prefix in ("DASHSCOPE", "DEEPSEEK"):
        monkeypatch.setenv(f"{prefix}_RETRIES", "1")
        monkeypatch.setenv(f"{prefix}_TIMEOUT", "20")
    monkeypatch.setattr(cloud, "_observed", {"embedding": None, "chat": None})
    monkeypatch.setattr(cloud, "DIMENSION", 3)
    monkeypatch.setattr(asyncio, "sleep", skip_backoff)
    factory = partial(httpx.AsyncClient, transport=httpx.MockTransport(handler), trust_env=False)
    monkeypatch.setattr(httpx, "AsyncClient", factory)
    return replies, calls


def embedding(vector, **metadata):
    return httpx.Response(
        200,
        json={"output": {"embeddings": [{"index": 0, "type": "vl", "embedding": vector}]}, **metadata},
    )


async def chat():
    return [s async for s in cloud.stream_chat([{"role": "user", "content": "这是什么？"}])]


def test_separate_keys_and_offline_errors(transport, monkeypatch):
    monkeypatch.delenv("DASHSCOPE_API_KEY")
    assert cloud.configured() == {"embedding": False, "chat": True}
    with pytest.raises(cloud.CloudError) as error:
        asyncio.run(cloud.embed(text="青铜器"))
    assert error.value.code == "embedding_config"
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    with pytest.raises(cloud.CloudError) as error:
        asyncio.run(chat())
    assert error.value.code == "chat_config"
    assert not transport[1]


def test_native_embedding_contract_and_transient_retry(transport):
    replies, calls = transport
    replies.extend([httpx.Response(429), embedding([0.5, 0, 1]), embedding([0.3, 0.4, 0])])
    assert asyncio.run(cloud.embed(image=b"abc")) == [0.5, 0.0, 1.0]
    assert asyncio.run(cloud.embed(text="贾湖骨笛")) == [0.3, 0.4, 0.0]
    assert len(calls) == 3
    assert calls[0].url.host == "dashscope.aliyuncs.com"
    assert calls[0].content == calls[1].content
    assert json.loads(calls[1].content) == {
        "model": cloud.EMBED_MODEL,
        "input": {"contents": [{"image": "data:image/jpeg;base64,YWJj"}]},
        "parameters": {"enable_fusion": False, "dimension": 3},
    }
    assert json.loads(calls[2].content)["input"] == {"contents": [{"text": "贾湖骨笛"}]}
    assert cloud.observed_models()["embedding"] is None


def vision_reply(result):
    return httpx.Response(200, json={"model": cloud.VISION_MODEL, "choices": [
        {"finish_reason": "stop", "message": {"content": json.dumps(result)}}]})


def test_only_one_comparison_request_for_all_reference_images(transport, monkeypatch):
    replies, calls = transport
    replies.append(vision_reply({"candidate": 2, "detail": True}))
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    refs = [({"名称": "甲"}, b"A", None), ({"名称": "乙"}, b"B", b"B-detail")]
    assert asyncio.run(cloud.choose_artifact(b"visitor", refs)) == (2, True)
    call, = calls
    assert call.url.host == "dashscope.aliyuncs.com" and call.url.path.endswith("/chat/completions")
    body = json.loads(call.content)
    assert body["model"] == "qwen3-vl-plus" and not body["enable_thinking"]
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"]["properties"]["candidate"]["enum"] == [0, 1, 2]
    content = body["messages"][1]["content"]
    assert [item["image_url"]["url"].split(",")[1] for item in content if item["type"] == "image_url"] == [
        "dmlzaXRvcg==", "QQ==", "Qg==", "Qi1kZXRhaWw="]


@pytest.mark.parametrize("result", [
    {"candidate": -1, "detail": False}, {"candidate": 2, "detail": False},
    {"candidate": True, "detail": False}, {"candidate": 1, "detail": True},
    {"candidate": 1, "detail": "false"}, {"artifact_id": "foreign"}, None,
])
def test_malformed_or_unoffered_vision_answers_are_not_used(transport, result):
    transport[0].append(vision_reply(result))
    with pytest.raises(cloud.CloudError) as error:
        asyncio.run(cloud.choose_artifact(b"visitor", [({}, b"one", None)]))
    assert error.value.code == "vision_protocol"


@pytest.mark.parametrize("params", [{}, {"text": " "}, {"image": b""}, {"text": "青铜", "image": b"x"}])
def test_embedding_rejects_multiple_or_empty_inputs(params):
    with pytest.raises(ValueError):
        asyncio.run(cloud.embed(**params))


@pytest.mark.parametrize(
    ("reply", "code"),
    [
        (embedding([1, 2]), "embedding_dimension"),
        (embedding([1, 2, 3], model="unknown"), "embedding_model"),
        (embedding([0, 0, 0]), "embedding_protocol"),
        (embedding([True, 1, 0]), "embedding_protocol"),
        (httpx.Response(200, json={"output": {"embeddings": []}}), "embedding_protocol"),
        (httpx.Response(200, text="<html>error</html>"), "embedding_protocol"),
        (httpx.Response(401, text="test-only"), "embedding_auth"),
    ],
)
def test_embedding_errors_are_not_empty_matches(transport, reply, code):
    replies, calls = transport
    replies.append(reply)
    with pytest.raises(cloud.CloudError) as error:
        asyncio.run(cloud.embed(text="测试"))
    assert error.value.code == code
    assert "test-only" not in str(error.value)
    assert len(calls) == 1


def test_timeout_after_retry(transport):
    replies, calls = transport
    replies.extend([httpx.ConnectError("test-only"), httpx.ReadTimeout("test-only")])
    with pytest.raises(cloud.CloudError) as error:
        asyncio.run(chat())
    assert error.value.code == "chat_timeout"
    assert "test-only" not in error.value.message
    assert len(calls) == 2


def event(delta, reason=None):
    chunk = {"model": "deepseek-flash", "choices": [{"delta": delta, "finish_reason": reason}]}
    return "data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n"


def test_chat_only_streams_answer(transport):
    replies, calls = transport
    sse = (
        ": keep-alive\n\n"
        + event({"role": "assistant", "reasoning_content": "不要转发"})
        + event({"content": "莲鹤"})
        + event({"content": "方壶"})
        + event({}, "stop")
        + "data: [DONE]\n\n"
    )
    replies.append(httpx.Response(200, text=sse))
    assert asyncio.run(chat()) == ["莲鹤", "方壶"]
    assert cloud.observed_models()["chat"] == "deepseek-flash"
    assert calls[0].url.host == "api.deepseek.com"
    request = json.loads(calls[0].content)
    assert request["model"] == cloud.CHAT_MODEL and request["stream"] is True
    assert request["thinking"] == {"type": "disabled"}


@pytest.mark.parametrize(
    ("sse", "code"),
    [
        ("data: [DONE]\n", "chat_incomplete"),
        (event({"content": "讲到一半"}), "chat_incomplete"),
        (event({"content": "内容"}, "length") + "data: [DONE]\n", "chat_incomplete"),
        ('data: {"error": "test-only"}\n', "chat_protocol"),
    ],
)
def test_incomplete_chat_not_replayed(transport, sse, code):
    replies, calls = transport
    replies.append(httpx.Response(200, text=sse))
    with pytest.raises(cloud.CloudError) as error:
        asyncio.run(chat())
    assert error.value.code == code
    assert "test-only" not in str(error.value)
    assert len(calls) == 1
