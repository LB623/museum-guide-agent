"""Single-owner Qdrant collections and the resumable, explicit build command."""
import asyncio
import argparse
from dataclasses import dataclass
import hashlib
import json
import math
import os
from uuid import uuid5, NAMESPACE_URL

from qdrant_client import QdrantClient, models as qm

from . import DATA, catalog_runtime, cloud, is_demo
from .catalog import read_catalog
from .local import LocalIndex
from .photos import normalize

IMAGES = "artifact_images"
TEXTS = "artifact_passages"
# Easy to confuse with paired or similar holdings in other museums.
AMBIGUOUS = {"nmc-250872", "nmc-247218", "nmc-250793"}


@dataclass(frozen=True)
class Entry:
    collection: str
    point: str
    payload: dict
    value: str


def entries(records):
    for a in records.values():
        for collection, rows in ((IMAGES, a.images), (TEXTS, a.passages)):
            for row in [*rows, *a.parts]:
                is_image = collection == IMAGES
                label = row.caption if is_image else row.title
                section = getattr(row, "name", "")
                value = row.file if is_image else f"{a.name}（{a.period}，{a.category}，{a.material}）{section}\n{row.text}"
                data = (DATA / value).read_bytes() if is_image else value.encode()
                fingerprint = hashlib.sha256(b"v1:" + data).hexdigest()
                yield Entry(collection, str(uuid5(NAMESPACE_URL, row.id)), {
                    "artifact_id": a.id, "part": row.id, "source": row.source if is_image else row.url,
                    "part_id": row.id if section else None, "label": label, "hash": fingerprint,
                    "model": cloud.EMBED_MODEL, "dimension": cloud.DIMENSION
                }, value)


class Index:
    def __init__(self, records, path=None):
        self.cache = None
        if path is None:
            runtime = catalog_runtime()
            self.cache = (runtime.parent if is_demo() else runtime) / "embeddings"
            path = runtime / "qdrant"
        self.records = records
        self.parts = {p.id: p for a in records.values() for p in [*a.passages, *a.parts]}
        self.data = list(entries(records))
        self.client = QdrantClient(path=str(path), force_disable_check_same_thread=True)
        self.saved = {name: {} for name in [IMAGES, TEXTS]}
        self.other_size = set()
        for name, saved in self.saved.items():
            if self.client.collection_exists(name):
                info = self.client.get_collection(name)
                if info.config.params.vectors.size != cloud.DIMENSION:
                    self.other_size.add(name)
                    continue
                offset = None
                while True:
                    points, offset = self.client.scroll(name, limit=100, offset=offset, with_vectors=False)
                    saved.update({str(p.id): p.payload for p in points})
                    if offset is None:
                        break

    def close(self):
        self.client.close()

    def ready(self, name):
        expected = {e.point: e.payload for e in self.data if e.collection == name}
        return bool(expected) and expected == self.saved[name]

    async def _embedding(self, entry):
        """Share reference vectors between full and demo without caching uploads."""
        cache_file = None
        if self.cache:
            tag = f"{entry.collection}:{entry.payload['hash']}:{cloud.EMBED_MODEL}:{cloud.DIMENSION}"
            self.cache.mkdir(parents=True, exist_ok=True)
            cache_file = self.cache / (hashlib.sha256(tag.encode()).hexdigest() + ".json")
            try:
                cached = json.loads(cache_file.read_bytes())
                if (isinstance(cached, list) and len(cached) == cloud.DIMENSION and any(cached)
                        and all(type(v) in (float, int) and math.isfinite(v) for v in cached)):
                    return cached
            except (OSError, ValueError, OverflowError):
                pass
        if entry.collection == IMAGES:
            raw = (DATA / entry.value).read_bytes()
            if hashlib.sha256(b"v1:" + raw).hexdigest() != entry.payload["hash"]:
                raise ValueError("图片在启动后发生变化，请重新检查图库。")
            photo = await asyncio.to_thread(normalize, raw, reference=True)
            vector = await cloud.embed(image=photo)
        else:
            vector = await cloud.embed(text=entry.value)
        if len(vector) != cloud.DIMENSION:
            raise ValueError(f"向量长度 {len(vector)} 与配置不符")
        if cache_file:
            temp = cache_file.with_suffix(".tmp")
            temp.write_text(json.dumps(vector), encoding="utf-8")
            temp.replace(cache_file)
        return vector

    def progress(self, name):
        entries = [e for e in self.data if e.collection == name]
        return len(entries), sum(self.saved[name].get(e.point) == e.payload for e in entries)

    async def build(self, *, limit=None, images_only=False):
        # The web button must not send passages or prune a separate text collection.
        collections = (IMAGES,) if images_only else (IMAGES, TEXTS)
        subset = list(self.records)[:limit]
        pending = [e for e in self.data if e.collection in collections and e.payload["artifact_id"] in subset
                   and self.saved[e.collection].get(e.point) != e.payload]
        new = 0
        print(f"选定 {len(subset)} 件，待更新 {len(pending)} 条", flush=True)
        for e in pending:
            name = e.collection
            old = self.saved[name].get(e.point)
            if old and all(old[k] == e.payload[k] for k in ("hash", "model", "dimension")):
                self.client.overwrite_payload(name, e.payload, points=[e.point])
            else:
                vector = await self._embedding(e)
                if name in self.other_size:
                    self.client.delete_collection(name)
                    self.other_size.remove(name)
                if not self.client.collection_exists(name):
                    self.client.create_collection(name, vectors_config=qm.VectorParams(
                        size=len(vector), distance=qm.Distance.COSINE))
                self.client.upsert(name, points=[qm.PointStruct(id=e.point, vector=vector, payload=e.payload)])
                new += 1
                print(f"已向量化 {new}  {e.payload['part']}  {len(vector)} 维", flush=True)
            self.saved[name][e.point] = e.payload
        if limit is None:
            for name in collections:
                saved = self.saved[name]
                extra = set(saved) - {e.point for e in self.data if e.collection == name}
                if extra:
                    self.client.delete(name, points_selector=list(extra))
                    for key in extra:
                        del saved[key]
        return new

    def rank_images(self, vector):
        results = self.client.query_points(IMAGES, query=vector, limit=len(self.saved[IMAGES])).points
        scores, parts = {}, {}
        for hit in results:
            key = hit.payload["artifact_id"]
            if key in self.records:
                if key not in scores:
                    scores[key] = hit.score
                    parts[key] = hit.payload.get("part_id")
                elif scores[key] - hit.score < .025:
                    parts[key] = None  # too close to infer a specific detail
        return sorted(scores.items(), key=lambda item: -item[1]), parts

    def rank(self, vector):
        return self.rank_images(vector)[0]

    def passages(self, artifact_id, vector, limit=3):
        query_filter = qm.Filter(must=[qm.FieldCondition(
            key="artifact_id", match=qm.MatchValue(value=artifact_id))])
        hits = self.client.query_points(TEXTS, query=vector, query_filter=query_filter, limit=limit).points
        return [self.parts[h.payload["part"]] for h in hits]


def decide(ranks):
    # Cosine is a ranking signal, not a posterior probability.
    low = float(os.getenv("MATCH_FLOOR", "0.77"))
    high = float(os.getenv("MATCH_DIRECT", "0.94"))
    gap = float(os.getenv("MATCH_GAP", "0.12"))
    if not ranks or ranks[0][1] < low:
        return "unmatched", []
    key, best = ranks[0]
    if key not in AMBIGUOUS and best >= high and (len(ranks) == 1 or best - ranks[1][1] >= gap):
        return "matched", [key]
    return "confirm", [k for k, score in ranks[:3] if score >= low and best - score <= 0.13]


async def run(limit, local_only=False, images_only=False):
    records = read_catalog()
    local = LocalIndex(records)
    print(f"本地识别已就绪，{len(records)} 件文物，{len(local.refs)} 张整体与局部图", flush=True)
    if images_only and not cloud.configured()["embedding"]:
        raise SystemExit("请先在设置中保存百炼 API Key。")
    if local_only or not cloud.configured()["embedding"]:
        print("仅更新本地特征，未调用云服务。")
        return
    idx = Index(records)
    try:
        count = await idx.build(limit=limit, images_only=images_only)
        print(f"完成，本次新增向量 {count}，图片 {len(idx.saved[IMAGES])}，段落 {len(idx.saved[TEXTS])}")
    except cloud.CloudError as exc:
        raise SystemExit(exc.message + " 已保留完成部分，可再次运行。") from None
    finally:
        idx.close()


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--limit", type=int)
    args.add_argument("--demo", action="store_true", help="仅为精简导览建立独立索引")
    group = args.add_mutually_exclusive_group()
    group.add_argument("--local-only", action="store_true", help="仅更新本地图像特征，不调用云服务")
    group.add_argument("--images-only", action="store_true", help="仅用百炼 Qwen 计算整体及部位图向量")
    options = args.parse_args()
    if options.demo:
        os.environ["NMC_DEMO"] = "1"
    asyncio.run(run(options.limit, options.local_only, options.images_only))
