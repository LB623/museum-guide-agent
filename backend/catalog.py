"""Import the curated file into SQLite. Only replace the snapshot when it has changed."""
from hashlib import sha256
import json

from sqlalchemy import ForeignKey, String, create_engine, select, delete
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from . import DATA, RUNTIME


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


def read_catalog(data=DATA, runtime=RUNTIME):
    runtime.mkdir(parents=True, exist_ok=True)
    engine = create_engine("sqlite:///" + (runtime / "catalog.db").as_posix())
    Base.metadata.create_all(engine)
    source = json.loads((data / "catalog.json").read_bytes())
    supplements = data / "eval" / "supplement" / "images.json"
    if supplements.exists():
        by_id = {row["id"]: row for row in source}
        for image in json.loads(supplements.read_bytes()):
            target = by_id[image["id"]]
            target["images"].append({"file": "eval/supplement/" + image["file"],
                "caption": image["caption"] + " · " + image["credit"], "source": image["source"]})
    raw = json.dumps(source, ensure_ascii=False).encode()
    digest = sha256(raw).hexdigest()
    with Session(engine) as db:
        if db.get(Snapshot, digest) is None:
            for table in (Snapshot, Passage, Photo, Artifact):
                db.execute(delete(table))
            for index, item in enumerate(json.loads(raw)):
                key = item["id"]
                images, passages = item.pop("images"), item.pop("passages")
                if not images or not passages:
                    raise ValueError(f"档案不完整 {key}")
                for image in images:
                    file = (data / image["file"]).resolve()
                    if not (file.is_relative_to(data / "images") or file.parent == supplements.parent) or not file.is_file():
                        raise ValueError(f"图片路径无效 {file}")
                db.add(Artifact(position=index, **item,
                    images=[Photo(id=f"{key}/i/{i}", position=i, **p) for i, p in enumerate(images)],
                    passages=[Passage(id=f"{key}/p/{i}", position=i, **p) for i, p in enumerate(passages)]))
            db.add(Snapshot(fingerprint=digest))
            db.commit()
        records = db.scalars(select(Artifact).order_by(Artifact.position)).all()
    engine.dispose()
    return {a.id: a for a in records}
