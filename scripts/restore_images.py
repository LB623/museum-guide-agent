"""显式恢复已获使用许可的馆藏图片。默认不联网，不接触评测图片。"""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from time import sleep

import httpx


DATA = Path(__file__).resolve().parents[1] / "data"
LIMIT = 10 * 1024 * 1024
SOURCE = re.compile(
    r"https://www\.chnmus\.net/webfile/(?:"
    r"/ch_assets/images/collection/details/s/[a-zA-Z0-9_-]+\.png|"
    r"images/(?:[0-9]{6}/[0-9]{2}|attachement/jpg/site2/[0-9]{8})/[a-f0-9-]+\.(?:jpg|JPG))"
)


def manifest(data):
    hashes = {}
    for line in (data / "SHA256SUMS").read_text("ascii").splitlines():
        digest, name = line.split("  ", 1)
        if name in hashes or not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError(f"图片校验清单无效 {name}")
        hashes[name] = digest
    result = []
    for item in json.loads((data / "catalog.json").read_text("utf-8")):
        for image in item["images"]:
            name, url = image["file"], image["source"]
            if (not re.fullmatch(r"images/[a-z0-9-]+\.(?:jpg|png)", name)
                    or not SOURCE.fullmatch(url) or name not in hashes):
                raise ValueError(f"图片路径、来源或校验清单异常 {name}")
            result.append((Path(name).name, url, hashes.pop(name)))
    if not result or hashes:
        raise ValueError("图片清单与档案不一致")
    return result


def download(client, url, retries):
    for attempt in range(retries + 1):
        try:
            with client.stream("GET", url, follow_redirects=False) as response:
                response.raise_for_status()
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
        raise ValueError("请提供包含授权图片的 images 目录")
    files = manifest(data)
    dest = data / "images"
    if dest.is_symlink() or dest.resolve() != dest:
        raise ValueError("目标目录不能是链接")
    dest.mkdir(exist_ok=True)
    restored = skipped = failed = 0
    with (httpx.Client(timeout=25) if download_images else nullcontext()) as client:
        for name, url, digest in files:
            target = dest / name
            try:
                if target.is_symlink():
                    raise ValueError("拒绝写入链接")
                if target.exists():
                    if not target.is_file() or sha256(target.read_bytes()).hexdigest() != digest:
                        raise ValueError("本地文件不同，已保留原件")
                    skipped += 1
                    continue
                if from_dir is not None:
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
                print(f"[{restored + skipped}/{len(files)}] {name}", flush=True)
            except (OSError, ValueError, httpx.HTTPError) as exc:
                print(f"{name} 恢复失败 · {exc}", file=sys.stderr)
                failed += 1
    print(f"恢复 {restored} 张，已验证并跳过 {skipped} 张，失败 {failed} 张")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description="仅限已取得相关使用许可者恢复本地馆藏图片")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--from-dir", type=Path, help="从已有授权 images 目录离线复制")
    mode.add_argument("--download", action="store_true", help="从河南博物院官网获取缺少的图片")
    parser.add_argument("--retries", type=int, default=2, choices=range(6), help="网络重试次数，默认 2")
    args = parser.parse_args()
    try:
        return restore(from_dir=args.from_dir, download_images=args.download, retries=args.retries)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
