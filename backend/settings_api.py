"""Loopback-only settings API. Never serialize the submitted credentials."""
import json
from fastapi import APIRouter, HTTPException, Request

from . import cloud, settings
from .key_store import KeyStoreError

router = APIRouter(prefix="/api/settings", tags=["模型设置"])


def check_service(service: str):
    if service not in settings.ENV:
        raise HTTPException(404, "未知的模型服务。")


async def submitted_key(request: Request, optional=False) -> str | None:
    # FastAPI's standard validation error embeds invalid input. Parse explicitly
    # to keep both malformed JSON and field values out of error responses.
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "请通过设置页提交密钥。")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 4096:
            raise HTTPException(413, "密钥内容过长。")
        raw.extend(chunk)
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        raise HTTPException(400, "密钥数据格式错误。") from None
    if optional and body == {}:
        return None
    if not isinstance(body, dict) or set(body) != {"key"} or not isinstance(body["key"], str):
        raise HTTPException(422, "请填写 API Key。")
    key = body["key"].strip()
    if not (8 <= len(key) <= 512 and key.isascii() and key.isprintable() and " " not in key):
        raise HTTPException(422, "请粘贴完整的 API Key，不要包含空格、换行或中文。")
    return key


@router.get("")
def get_settings():
    return {
        service: {
            "source": settings.source(service),
            "model": model,
            "has_environment": bool(settings.environment_key(service)),
        }
        for service, model in (("chat", cloud.CHAT_MODEL), ("embedding", cloud.EMBED_MODEL))
    }


@router.put("/{service}")
async def save_key(service: str, request: Request):
    check_service(service)
    value = await submitted_key(request)
    try:
        settings.store.set(service, value)
    except KeyStoreError:
        raise HTTPException(503, "保存失败，请检查 Windows 账户和项目目录写入权限。") from None
    return get_settings()


@router.delete("/{service}")
def remove_key(service: str):
    check_service(service)
    try:
        settings.store.delete(service)
    except KeyStoreError:
        raise HTTPException(503, "移除失败，请检查项目目录写入权限。") from None
    return get_settings()


@router.post("/{service}/test")
async def test_connection(service: str, request: Request):
    check_service(service)
    # An unsaved draft is passed only to this one request. Never swap globals
    # or mutate process environment variables, even for a short-lived test.
    key = await submitted_key(request, optional=True)
    try:
        if service == "embedding":
            result = await cloud.embed(text="中国国家博物馆", api_key=key)
            return {"message": f"连接成功，已收到 {len(result)} 维向量。"}
        messages = [{"role": "user", "content": "请只回复一个字：好"}]
        async for _ in cloud.stream_chat(messages, api_key=key):
            pass
        return {"message": "连接成功，已收到完整的流式回答。"}
    except cloud.CloudError as exc:
        raise HTTPException(503, exc.message) from None
