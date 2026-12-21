"""Import the curated file into SQLite. Only replace the snapshot when it has changed."""
from hashlib import sha256
import json

from sqlalchemy import ForeignKey, String, create_engine, select, delete
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from . import DATA, catalog_runtime, is_demo


class Base(DeclarativeBase):
    pass


class Snapshot(Base):
    __tablename__ = "snapshot"
    fingerprint: Mapped[str] = mapped_column(primary_key=True)


class Artifact(Base):
    __tablename__ = "artifact"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    position: Mapped[int]
    name: Mapped[str]
    dynasty: Mapped[str]
    period: Mapped[str]
    category: Mapped[str]
    dimensions: Mapped[str]
    origin: Mapped[str]
    summary: Mapped[str]
    warning: Mapped[str]
    images: Mapped[list["Photo"]] = relationship(order_by="Photo.position", lazy="selectin")
    passages: Mapped[list["Passage"]] = relationship(order_by="Passage.position", lazy="selectin")

    def card(self):
        return {**{k: getattr(self, k) for k in ("id", "name", "dynasty", "category", "period", "summary")},
                "cover": "/" + self.images[0].file}

    def detail(self):
        sources = {p.url: p.title for p in self.passages}
        return {**self.card(), "origin": self.origin, "dimensions": self.dimensions, "warning": self.warning,
                "images": [{"url": "/" + i.file, "caption": i.caption, "source": i.source} for i in self.images],
                "passages": [{"text": p.text, "title": p.title, "url": p.url} for p in self.passages],
                "sources": [{"title": title, "url": url} for url, title in sources.items()]}


class Part:
    id: Mapped[str] = mapped_column(primary_key=True)
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifact.id"), index=True)
    position: Mapped[int]


class Photo(Part, Base):
    __tablename__ = "photo"
    file: Mapped[str]
    caption: Mapped[str]
    source: Mapped[str]


class Passage(Part, Base):
    __tablename__ = "passage"
    text: Mapped[str]
    title: Mapped[str]
    url: Mapped[str]


def _verify_images(root, folder, images):
    # Check even when SQLite has a matching snapshot. A photo may have been
    # removed or replaced since the previous startup.
    manifest = root / "SHA256SUMS"
    hashes = None
    if manifest.is_file():
        hashes = {}
        for line in manifest.read_text("ascii").splitlines():
            digest, name = line.split("  ", 1)
            if name in hashes:
                raise ValueError(f"图片校验清单包含重复路径 {name}")
            hashes[name] = digest
    for image in images:
        name = image["file"]
        path = root / name
        if path.parent != folder or path.resolve().parent != folder or not path.is_file():
            raise ValueError(f"图片路径无效 {path}")
        if hashes is not None and hashes.pop(name, None) != sha256(path.read_bytes()).hexdigest():
            raise ValueError(f"图片校验失败 {path}")
    if hashes:
        raise ValueError(f"图片清单与档案不一致 {manifest}")


def _source(data):
    rows = json.loads((data / "catalog.json").read_bytes())
    folder = data / "eval" / "supplement"
    manifest = folder / "images.json"
    if is_demo():
        if not manifest.is_file():
            raise ValueError("精简版需要 data/eval/supplement/images.json 及其配套图片")
        for row in rows:
            row["images"] = []
    else:
        _verify_images(data, data / "images", (img for row in rows for img in row["images"]))
    if manifest.is_file():
        supplements = json.loads(manifest.read_bytes())
        _verify_images(folder, folder, supplements)
        by_id = {row["id"]: row for row in rows}
        for image in supplements:
            by_id[image["id"]]["images"].append({
                "file": "eval/supplement/" + image["file"],
                "caption": image["caption"] + " · " + image["credit"], "source": image["source"]})
    if is_demo():
        rows = [row for row in rows if row["images"]]
    if not rows or any(not row["images"] or not row["passages"] for row in rows):
        raise ValueError("馆藏档案或图片资料不完整")
    return rows


def read_catalog(data=None, runtime=None):
    source = _source(data if data is not None else DATA)
    runtime = catalog_runtime(runtime)
    runtime.mkdir(parents=True, exist_ok=True)
    engine = create_engine("sqlite:///" + (runtime / "catalog.db").as_posix())
    Base.metadata.create_all(engine)
    raw = json.dumps(source, ensure_ascii=False).encode()
    digest = sha256(raw).hexdigest()
    with Session(engine) as db:
        if db.get(Snapshot, digest) is None:
            for table in (Snapshot, Passage, Photo, Artifact):
                db.execute(delete(table))
            for index, item in enumerate(json.loads(raw)):
                key = item["id"]
                images, passages = item.pop("images"), item.pop("passages")
                db.add(Artifact(position=index, **item,
                    images=[Photo(id=f"{key}/i/{i}", position=i, **p) for i, p in enumerate(images)],
                    passages=[Passage(id=f"{key}/p/{i}", position=i, **p) for i, p in enumerate(passages)]))
            db.add(Snapshot(fingerprint=digest))
            db.commit()
        records = db.scalars(select(Artifact).order_by(Artifact.position)).all()
    engine.dispose()
    return {a.id: a for a in records}
