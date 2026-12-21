"""One in-process, resumable image-only build for the running gallery."""
import asyncio
from contextlib import suppress
import logging

from fastapi import HTTPException

from . import cloud
from .index import IMAGES


class ImageBuild:
    def __init__(self, index, total):
        self.index = index
        self.total = total
        self.task = None
        self.error = None

    def snapshot(self):
        if self.index is None:
            return dict(status="failed", total=self.total, completed=0, pending=self.total,
                        ready=False, message="无法打开向量库，请关闭其他导览或索引进程后重启。")
        total, completed = self.index.progress(IMAGES)
        ready = self.index.ready(IMAGES)
        if self.task and not self.task.done():
            status, message = "running", f"正在计算图像向量，已完成 {completed} / {total} 张。"
        elif ready:
            status, message = "completed", f"全部 {total} 张图像向量已就绪。"
        elif self.error:
            status, message = "failed", self.error
        else:
            status, message = "idle", f"已有 {completed} 张，待更新 {total - completed} 张。"
        return dict(status=status, total=total, completed=completed, pending=total - completed,
                    ready=ready, message=message)

    def start(self):
        # Called on the ASGI event loop with no await between checking and
        # registering the task. Multiple tabs therefore share the same run.
        current = self.snapshot()
        if self.index is None:
            raise HTTPException(503, current["message"])
        if current["ready"] or current["status"] == "running":
            return current
        if not cloud.configured()["embedding"]:
            raise HTTPException(409, "请先在设置中保存可用的百炼 API Key。")
        self.error = None
        self.task = asyncio.create_task(self._build())
        return self.snapshot()

    async def _build(self):
        try:
            await self.index.build(images_only=True)
            if not self.index.ready(IMAGES):
                self.error = "图片索引尚不完整，请检查图库后继续计算。"
        except cloud.CloudError as exc:
            self.error = exc.message + " 已保留进度，可继续计算。"
        except Exception as exc:
            logging.warning("图像建库中断，错误类型 %s", type(exc).__name__)
            self.error = "图像建库中断，已保留进度。请检查图库与存储空间后重试。"

    async def close(self):
        if self.task and not self.task.done():
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
