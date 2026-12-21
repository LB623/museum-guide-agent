"""仅在后端访问百炼和 DeepSeek。错误中不传递请求、响应原文或密钥。"""

import asyncio
import base64
import json
import math
import os
import re
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import cache

import certifi
import httpx
from . import settings
from .key_store import KeyStoreError

EMBED_MODEL = os.getenv("DASHSCOPE_MODEL", "").strip() or "qwen3-vl-embedding"
CHAT_MODEL = os.getenv("DEEPSEEK_MODEL", "").strip() or "deepseek-flash"
DIMENSION = int(os.getenv("EMBED_DIMENSION") or "2560")

_URLS = {
    "embedding": "https://dashscope.aliyuncs.com/api/v1/services/embeddings/"
                 "multimodal-embedding/multimodal-embedding",
    "chat": "https://api.deepseek.com/chat/completions",
}
_NAMES = {"embedding": "百炼向量服务", "chat": "DeepSeek 导览服务"}
_observed: dict[str, str | None] = dict.fromkeys(_URLS)


class CloudError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def configured() -> dict[str, bool]:
    """仅表示后端是否填写密钥，不意味着在线、权限正常或有余额。"""
    return {service: settings.source(service) in ("local", "env") for service in settings.ENV}


def observed_models() -> dict[str, str | None]:
    """最近一次成功返回的模型标识。百炼原生接口可能不返回该字段。"""
    return _observed.copy()


def _observe(service: str, name: str | None) -> None:
    if name is None:
        return
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", name):
        raise CloudError(f"{service}_protocol", f"{_NAMES[service]}返回的模型标识异常。")
    if service == "embedding" and name != EMBED_MODEL:
        raise CloudError("embedding_model", "百炼返回的模型与本地索引配置不一致，请核对后端配置。")
    _observed[service] = name


def _status_error(service: str, status: int) -> CloudError:
    if service == "chat" and status in (400, 422):
        return CloudError("chat_input", f"DeepSeek 未接受本次输入，请检查模型或图片格式（HTTP {status}）。")
    code, hint = {
        401: ("auth", "密钥无效，请检查后端配置。"),
        402: ("quota", "额度不足，请检查账户余额。"),
        403: ("forbidden", "访问受限，请检查账户权限和额度。"),
        408: ("timeout", "响应超时，请稍后重试。"),
        413: ("too_large", "请求过大，请缩小照片后重试。"),
        429: ("busy", "请求过于频繁，请稍后重试。"),
    }.get(status, ("unavailable", "暂不可用，请稍后重试。"))
    return CloudError(f"{service}_{code}", f"{_NAMES[service]}{hint}（HTTP {status}）")


@cache
def _tls_context() -> ssl.SSLContext:
    # 复用已校验的根证书，避免 Windows 每张图都重新加载多次证书库。
    return ssl.create_default_context(cafile=certifi.where())


@asynccontextmanager
async def _response(service: str, payload: dict, api_key: str | None = None) -> AsyncIterator[httpx.Response]:
    prefix, name = settings.ENV[service], _NAMES[service]
    try:
        key = api_key if api_key is not None else settings.key_for(service)
    except KeyStoreError:
        raise CloudError(f"{service}_config", f"无法读取{name}的本机密钥，请在设置页重新保存或移除。") from None
    if not key or not key.isascii() or not key.isprintable():
        raise CloudError(f"{service}_config", f"{name}的密钥尚未正确配置。")
    try:
        seconds = float(os.getenv(f"{prefix}_TIMEOUT") or (25 if service == "embedding" else 45))
        retries = int(os.getenv(f"{prefix}_RETRIES") or 1)
        if not (0 < seconds <= 300 and 0 <= retries <= 3):
            raise ValueError
    except ValueError:
        raise CloudError(f"{service}_config", f"{name}的超时或重试次数配置错误。") from None

    # 流式回答一旦开始交给调用方，就不重放请求，避免重复输出。
    handed_off = False
    timeout = httpx.Timeout(seconds, connect=min(6.0, seconds))
    async with httpx.AsyncClient(timeout=timeout, verify=_tls_context()) as client:
        for attempt in range(retries + 1):
            if attempt:
                await asyncio.sleep(0.6 * 2 ** (attempt - 1))
            try:
                async with client.stream(
                    "POST", _URLS[service], headers={"Authorization": f"Bearer {key}"}, json=payload
                ) as response:
                    status = response.status_code
                    if status in {408, 429, 500, 502, 503, 504} and attempt < retries:
                        continue
                    if not response.is_success:
                        raise _status_error(service, status)
                    if service == "embedding":
                        await response.aread()
                    handed_off = True
                    yield response
                    return
            except httpx.RequestError as exc:
                if not handed_off and attempt < retries:
                    continue
                if isinstance(exc, httpx.TimeoutException):
                    raise CloudError(f"{service}_timeout", f"{name}响应超时，请稍后重试。") from None
                raise CloudError(f"{service}_network", f"{name}连接中断，请检查网络后重试。") from None


async def embed(*, text: str | None = None, image: bytes | None = None, api_key: str | None = None) -> list[float]:
    """一个段落或一张 JPEG 对应一条独立向量，不跨角度融合。"""
    if text is not None and text.strip() and image is None:
        item = {"text": text}
    elif image and text is None:
        item = {"image": "data:image/jpeg;base64," + base64.b64encode(image).decode("ascii")}
    else:
        raise ValueError("每次向量化需且仅需一个非空的文本或图片。")
    payload = {
        "model": EMBED_MODEL,
        "input": {"contents": [item]},
        "parameters": {"dimension": DIMENSION, "enable_fusion": False},
    }
    async with _response("embedding", payload, api_key) as response:
        try:
            data = response.json()
            (row,) = data["output"]["embeddings"]
            vector = row["embedding"]
            # Qwen3-VL 实测图像与文本均标记为 vl。其他模型可能返回 image 或 text。
            if row.get("index", 0) != 0 or row.get("type", "vl") not in ("vl", *item):
                raise ValueError
            if not isinstance(vector, list) or not any(vector) or not all(
                type(x) in (int, float) and math.isfinite(x) for x in vector
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError, OverflowError):
            raise CloudError("embedding_protocol", "百炼未返回有效的独立向量，请稍后重试。") from None
        if len(vector) != DIMENSION:
            raise CloudError(
                "embedding_dimension", f"百炼返回 {len(vector)} 维向量，当前配置要求 {DIMENSION} 维。"
            )
        _observe("embedding", data.get("model"))
        return [float(x) for x in vector]


async def stream_chat(messages: list[dict], *, api_key: str | None = None) -> AsyncIterator[str]:
    """透传图文消息，只向前端输出正文增量，要求成功的结束标记。"""
    payload = {
        "model": CHAT_MODEL,
        "messages": messages,
        "stream": True,
        "thinking": {"type": "disabled"},
        "temperature": 0.25,
        "max_tokens": 1024,
    }
    async with _response("chat", payload, api_key) as response:
        has_text = stopped = False
        async for line in response.aiter_lines():
            if not line.startswith("data:"):
                continue  # SSE 心跳和空行
            value = line[5:].strip()
            if value == "[DONE]":
                if has_text and stopped:
                    return
                break
            try:
                event = json.loads(value)
                choice = event["choices"][0]
                delta = choice["delta"].get("content")
                reason = choice.get("finish_reason")
                if stopped or (delta is not None and not isinstance(delta, str)):
                    raise ValueError
                _observe("chat", event.get("model"))
            except (ValueError, TypeError, IndexError, KeyError, AttributeError):
                raise CloudError("chat_protocol", "导览服务返回异常，请重试。") from None
            if reason not in (None, "stop"):
                raise CloudError("chat_incomplete", "讲解未生成完成，请换个问法再试。")
            stopped = reason == "stop"
            if delta:
                has_text = has_text or bool(delta.strip())
                yield delta
        raise CloudError("chat_incomplete", "未收到完整讲解，请检查网络后重试。")
