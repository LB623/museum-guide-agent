"""显式恢复已获使用许可的馆藏图片。默认不联网，不接触评测图片。"""
import argparse
from contextlib import nullcontext
from dataclasses import dataclass
from io import BytesIO
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from time import sleep

import httpx
from PIL import Image


DATA = Path(__file__).resolve().parents[1] / "data"
LIMIT = 10 * 1024 * 1024
SOURCE = re.compile(
    r"https://www\.chnmuseum\.cn/(?:zp/zpml/(?:(?:kgfjp|csp)/)?[0-9]{6}/P0[0-9]+"
    r"|zx/gbxw/[0-9]{6}/W[0-9]+|portals/0/web/zt/nmcinthesky/img/(?:b3|i3|i4))\.jpg"
)
FILENAME = re.compile(r"nmc/nmc-[0-9]{5,6}(?:-[0-9]{2})?\.jpg")


@dataclass(frozen=True)
class Resource:
    name: str
    url: str
    digest: str
    original: str | None = None
    crop: tuple | None = None


def manifest(data):
    hashes = {}
    for line in (data / "nmc/SHA256SUMS").read_text("ascii").splitlines():
        digest, name = line.split("  ", 1)
        if name in hashes or not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError(f"图片校验清单无效 {name}")
        hashes[name] = digest
    result = []
    for item in json.loads((data / "catalog.json").read_text("utf-8")):
        originals = {i["file"]: i["source"] for i in item["images"]}
        for image in [*item["images"], *(p["image"] for p in item.get("parts", []))]:
            name, url = image["file"], image["source"]
            if not FILENAME.fullmatch(name) or not SOURCE.fullmatch(url) or name not in hashes:
                raise ValueError(f"图片路径、来源或校验清单异常 {name}")
            crop = image.get("crop")
            original = None
            if crop is not None:
                if (originals.get(image["original"]) != url or len(crop) != 4
                        or not all(type(n) is int for n in crop)):
                    raise ValueError(f"局部图未关联同件原图或坐标异常 {name}")
                original = Path(image["original"]).name
                crop = tuple(crop)
            elif image.get("original", name) != name:
                raise ValueError(f"独立照片原图字段异常 {name}")
            result.append(Resource(Path(name).name, url, hashes.pop(name), original, crop))
    if not result or hashes:
        raise ValueError("图片清单与档案不一致")
    return result


def crop_bytes(photo, crop):
    left, top, right, bottom = crop
    with Image.open(photo) as source:
        if not (0 <= left < right <= source.width and 0 <= top < bottom <= source.height):
            raise ValueError("裁剪坐标超出原图")
        out = BytesIO()
        source.convert("RGB").crop(crop).save(out, format="JPEG", quality=95, subsampling=0)
        return out.getvalue()


def download(client, url, retries):
    for attempt in range(retries + 1):
        try:
            with client.stream("GET", url, follow_redirects=False) as response:
                response.raise_for_status()
                if "text/html" in response.headers.get("content-type", "").lower():
                    raise ValueError("官网返回网页，请检查图片链接或网页验证，亦可改用本地备份")
                body = bytearray()
                for chunk in response.iter_bytes(chunk_size=65536):
                    body.extend(chunk)
                    if len(body) > LIMIT:
                        raise ValueError("图片超过大小限制")
                return body
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            if attempt == retries or (code < 500 and code not in (408, 429)):
                raise
        except httpx.TransportError:
            if attempt == retries:
                raise
        sleep(min(2 ** attempt, 8))


def publish(path, content):
    # 同目录写完再发布。Windows rename 与 POSIX link 在目标已存在时都拒绝覆盖。
    temp = NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False)
    try:
        with temp:
            temp.write(content)
            temp.flush()
            os.fsync(temp.fileno())
        if os.name == "nt":
            os.rename(temp.name, path)
        else:
            os.link(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def restore(data=DATA, *, from_dir=None, download_images=False, retries=2):
    if (from_dir is None) != download_images or not 0 <= retries <= 5:
        raise ValueError("请选择一种恢复方式，重试次数应为 0 至 5")
    if from_dir is not None and not from_dir.is_dir():
        raise ValueError("请提供包含授权图片的 nmc 目录")
    files = manifest(data)
    dest = data / "nmc"
    if dest.is_symlink() or dest.resolve() != dest:
        raise ValueError("目标目录不能是链接")
    dest.mkdir(exist_ok=True)
    restored = skipped = failed = 0
    digests = {r.name: r.digest for r in files}
    originals = sum(r.original is None for r in files)
    print(f"清单共 {len(files)} 张，含 {originals} 张原图与 {len(files)-originals} 张本地裁剪图。"
          "现有同名文件会保留，缺失文件校验通过才写入。", flush=True)
    with (httpx.Client(timeout=25) if download_images else nullcontext()) as client:
        for position, resource in enumerate(files, 1):
            name, url, digest = resource.name, resource.url, resource.digest
            target = dest / name
            try:
                if target.is_symlink():
                    raise ValueError("拒绝写入链接")
                if target.exists():
                    if not target.is_file() or sha256(target.read_bytes()).hexdigest() != digest:
                        raise ValueError("本地文件不同，已保留原件")
                    skipped += 1
                    continue
                if resource.original is not None:
                    # A crop shares its source URL with the original. Obtain the
                    # original once, then reproduce each crop locally.
                    base = dest / resource.original
                    if base.is_symlink() or not base.is_file() or base.stat().st_size > LIMIT:
                        raise ValueError("本地原图缺失或无效")
                    raw = base.read_bytes()
                    if sha256(raw).hexdigest() != digests[resource.original]:
                        raise ValueError("本地原图校验失败，未裁剪")
                    content = crop_bytes(BytesIO(raw), resource.crop)
                elif from_dir is not None:
                    source = from_dir / name
                    if source.is_symlink() or not source.is_file() or source.stat().st_size > LIMIT:
                        raise ValueError("离线源文件缺失或无效")
                    content = source.read_bytes()
                else:
                    content = download(client, url, retries)
                if sha256(content).hexdigest() != digest:
                    raise ValueError("SHA-256 校验失败，未写入")
                publish(target, content)
                restored += 1
                print(f"[{position}/{len(files)}] {name}", flush=True)
            except (OSError, ValueError, httpx.HTTPError) as exc:
                print(f"[{position}/{len(files)}] {name} 恢复失败 · {exc}", file=sys.stderr)
                failed += 1
    print(f"恢复 {restored} 张，已验证并跳过 {skipped} 张，失败 {failed} 张")
    return 1 if failed else 0


def interactive(retries):
    print("国博馆藏图片恢复\n"
          "1  读取已有的 nmc 备份文件夹，全程离线\n"
          "2  我已取得相关使用许可，从中国国家博物馆官网下载缺少的原图")
    choice = input("请输入 1 或 2，按回车取消：").strip()
    if choice == "1":
        path = input("请粘贴或拖入存有原图的 nmc 文件夹，再按回车：").strip().strip('"')
        if path:
            return restore(from_dir=Path(path), retries=retries)
    elif choice == "2":
        return restore(download_images=True, retries=retries)
    print("已取消。")
    return 0


def main():
    parser = argparse.ArgumentParser(description="仅限已取得相关使用许可者恢复本地馆藏图片")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--interactive", action="store_true", help="选择备份文件夹或官网下载")
    mode.add_argument("--from-dir", type=Path, help="从已有授权 nmc 目录离线复制")
    mode.add_argument("--download", action="store_true", help="从中国国家博物馆官网获取缺少的图片")
    parser.add_argument("--retries", type=int, default=2, choices=range(6), help="网络重试次数，默认 2")
    args = parser.parse_args()
    try:
        if args.interactive:
            return interactive(args.retries)
        return restore(from_dir=args.from_dir, download_images=args.download, retries=args.retries)
    except (EOFError, KeyboardInterrupt):
        print("已停止。已恢复的文件会保留。")
        return 130
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
