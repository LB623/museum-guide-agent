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

from . import DATA, catalog_runtime, cloud
from .catalog import read_catalog
from .photos import normalize

IMAGES = "artifact_images"
TEXTS = "artifact_passages"


@dataclass(frozen=True)
class Entry:
    collection: str
    point: str
    payload: dict
    value: str


def entries(records):
    for a in records.values():
        for row in [*a.images, *a.passages]:
            is_image = hasattr(row, "file")
            collection = IMAGES if is_image else TEXTS
            value = row.file if is_image else f"{a.name}（{a.period}，{a.category}）\n{row.text}"
            data = (DATA / value).read_bytes() if is_image else value.encode()
            fingerprint = hashlib.sha256(b"v1:" + data).hexdigest()
            yield Entry(collection, str(uuid5(NAMESPACE_URL, row.id)), {
                "artifact_id": a.id, "part": row.id, "source": row.source if is_image else row.url,
                "label": row.caption if is_image else row.title, "hash": fingerprint,
                "model": cloud.EMBED_MODEL, "dimension": cloud.DIMENSION
            }, value)


class Index:
    def __init__(self, records, path=None):
        self.cache = catalog_runtime().parent / "embeddings" if path is None else None
        if path is None:
            path = catalog_runtime() / "qdrant"
        self.records = records
        self.parts = {p.id: p for a in records.values() for p in a.passages}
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

    async def _embedding(self, entry: Entry):
        """Only public catalog entries share a content cache across the two NMC modes."""
        cache_file = None
        if self.cache:
            tag = f"{entry.collection}:{entry.payload['hash']}:{cloud.EMBED_MODEL}:{cloud.DIMENSION}"
            self.cache.mkdir(parents=True, exist_ok=True)
            cache_file = self.cache / (hashlib.sha256(tag.encode()).hexdigest() + ".json")
            try:
                cached = json.loads(cache_file.read_bytes())
                if (isinstance(cached, list) and len(cached) == cloud.DIMENSION
                        and all(type(v) in (float, int) and math.isfinite(v) for v in cached)):
                    return cached
            except (OSError, ValueError, OverflowError):
                pass
        if entry.collection == IMAGES:
            vector = await cloud.embed(image=normalize((DATA / entry.value).read_bytes(), reference=True))
        else:
            vector = await cloud.embed(text=entry.value)
        if len(vector) != cloud.DIMENSION:
            raise ValueError(f"向量长度 {len(vector)} 与配置不符")
        if cache_file:
            temp = cache_file.with_suffix(".tmp")
            temp.write_text(json.dumps(vector), encoding="utf-8")
            temp.replace(cache_file)
        return vector

    async def build(self, *, limit=None):
        subset = list(self.records)[:limit]
        pending = [e for e in self.data if e.payload["artifact_id"] in subset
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
            for name, saved in self.saved.items():
                extra = set(saved) - {e.point for e in self.data if e.collection == name}
                if extra:
                    self.client.delete(name, points_selector=list(extra))
                    for key in extra:
                        del saved[key]
        return new

    def rank(self, vector):
        results = self.client.query_points(IMAGES, query=vector, limit=len(self.saved[IMAGES])).points
        scores = {}
        for hit in results:
            key = hit.payload["artifact_id"]
            if key in self.records:
                scores[key] = max(scores.get(key, -1.), hit.score)
        return sorted(scores.items(), key=lambda item: -item[1])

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
    ambiguous = key in {"nmc-owl", "nmc-basin", "nmc-dragon"}
    if not ambiguous and best >= high and (len(ranks) == 1 or best - ranks[1][1] >= gap):
        return "matched", [key]
    return "confirm", [k for k, score in ranks[:3] if score >= low and best - score <= 0.13]


async def run(limit):
    idx = Index(read_catalog())
    try:
        count = await idx.build(limit=limit)
        print(f"完成，本次新增向量 {count}，图片 {len(idx.saved[IMAGES])}，段落 {len(idx.saved[TEXTS])}")
    except cloud.CloudError as exc:
        raise SystemExit(exc.message + " 已保留完成部分，可再次运行。") from None
    finally:
        idx.close()


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--limit", type=int)
    args.add_argument("--demo", action="store_true", help="仅为精简导览建立独立索引")
    options = args.parse_args()
    if options.demo:
        os.environ["NMC_DEMO"] = "1"
    asyncio.run(run(options.limit))
