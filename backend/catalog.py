"""Validate the national collection and load a versioned SQLite snapshot."""
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image
from sqlalchemy import ForeignKey, JSON, String, create_engine, inspect, select, delete
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from . import DATA, MUSEUM, ROOT, catalog_runtime, is_demo


DYNASTY_FAMILIES = json.loads((ROOT / "data" / "dynasties.json").read_bytes())
DYNASTIES = sorted(DYNASTY_FAMILIES, key=len, reverse=True)
ERA_TERMS = {era + suffix for era in DYNASTIES for suffix in ("", "代", "朝", "时期")}
CATEGORY_ALIASES = {"青铜": "青铜器", "铜器": "青铜器", "陶瓷": "陶器"}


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
    measurements: Mapped[list[dict]] = mapped_column(JSON, default=list)
    origin: Mapped[str]
    summary: Mapped[str]
    warning: Mapped[str]
    museum: Mapped[str]
    material: Mapped[str]
    form: Mapped[str]
    usage: Mapped[str]
    craft: Mapped[str]
    decoration: Mapped[str]
    aliases: Mapped[list[str]] = mapped_column(JSON)
    tags: Mapped[list[str]] = mapped_column(JSON)
    images: Mapped[list["Photo"]] = relationship(order_by="Photo.position", lazy="selectin")
    passages: Mapped[list["Passage"]] = relationship(order_by="Passage.position", lazy="selectin")
    parts: Mapped[list["Section"]] = relationship(order_by="Section.position", lazy="selectin")

    @property
    def shape(self):
        return self.form

    def card(self):
        fields = ("id", "name", "dynasty", "category", "period", "summary", "aliases", "tags",
                  "museum", "material", "form", "usage", "craft", "decoration")
        return {**{k: getattr(self, k) for k in fields},
                "shape": self.shape, "credit": MUSEUM, "source": self.passages[0].url,
                "cover": "/" + self.images[0].file,
                "preview": "/api/previews/gallery/" + Path(self.images[0].file).name,
                "stage": "/api/previews/stage/" + Path(self.images[0].file).name,
                "part_count": len(self.parts)}

    def matches(self, query):
        terms = query.casefold().split()
        if not terms:
            return True
        # A named object or category fixes the subject. In “春秋 青铜 兵器”,
        # 青铜 describes the material, while “商周 青铜” abbreviates 青铜器.
        with_era = any(term in ERA_TERMS for term in terms)
        names = {name.casefold() for name in (self.name, *self.aliases)}
        subjects = names | {self.category}
        explicit_subject = not subjects.isdisjoint(terms)
        bronze = "青铜" in self.material.split("、")
        fields = [self.name, *self.aliases, *self.tags, self.period, self.dynasty, self.category,
                  self.material, self.form, self.usage, self.craft, self.decoration, self.museum,
                  self.summary, self.origin, *(v for part in self.parts for v in (part.name, *part.tags))]

        def bronze_subject(term):
            return term.startswith("青铜") and term[2:] in subjects

        def matches_term(term):
            if term in names:
                return True
            if bronze_subject(term) or (term == "青铜" and explicit_subject):
                return bronze
            if with_era and term in CATEGORY_ALIASES:
                return self.category == CATEGORY_ALIASES[term]
            # Split a bare era only at a category boundary. 唐三彩 is a name, not 唐 + 三彩.
            for era in DYNASTIES:
                if not term.startswith(era):
                    continue
                tail = term[len(era):]
                marker = next((s for s in ("时期", "代", "朝") if tail.startswith(s)), "")
                topic = tail.removeprefix(marker).removeprefix("的")
                qualified = bronze_subject(topic)
                if tail and not marker and topic not in subjects and topic not in CATEGORY_ALIASES and not qualified:
                    continue
                if self.dynasty != era and self.dynasty not in DYNASTY_FAMILIES[era]:
                    return False
                if qualified or (topic == "青铜" and explicit_subject):
                    return bronze
                if topic in CATEGORY_ALIASES:
                    return self.category == CATEGORY_ALIASES[topic]
                term = topic
                if not term:
                    return True
                break
            if term in ("金质", "黄金"):
                return "金" in self.material.split("、")
            return any(term in field.casefold() for field in fields)

        return all(matches_term(term) for term in terms)

    def part(self, part_id):
        return next((part for part in self.parts if part.id == part_id), None)

    def detail(self):
        sources = {p.url: p.title for p in [*self.parts, *self.passages]}
        sources.update({m["url"]: m["title"] for m in self.measurements})
        return {**self.card(), "measurements": self.measurements, "origin": self.origin, "dimensions": self.dimensions, "warning": self.warning,
                "images": [{"id": i.id, "url": "/" + i.file, "caption": i.caption, "source": i.source,
                            "credit": MUSEUM, "license": ""} for i in self.images],
                "passages": [{"id": p.id, "text": p.text, "title": p.title, "url": p.url} for p in self.passages],
                "parts": [p.detail() for p in self.parts],
                "sources": [{"title": title, "url": url} for url, title in sources.items()]}


class Owned:
    id: Mapped[str] = mapped_column(primary_key=True)
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifact.id"), index=True)
    position: Mapped[int]


class Illustration:
    file: Mapped[str]
    caption: Mapped[str]
    source: Mapped[str]


class Photo(Owned, Illustration, Base):
    __tablename__ = "photo"


class Passage(Owned, Base):
    __tablename__ = "passage"
    text: Mapped[str]
    title: Mapped[str]
    url: Mapped[str]


class Section(Owned, Illustration, Base):
    """One physical detail and its photograph have the same stable identifier."""
    __tablename__ = "section"
    name: Mapped[str]
    text: Mapped[str]
    tags: Mapped[list[str]] = mapped_column(JSON)
    url: Mapped[str]
    original: Mapped[str]
    crop: Mapped[list[int] | None] = mapped_column(JSON)

    @property
    def title(self):
        return f"{MUSEUM} · {self.name}"

    def detail(self):
        return {"id": self.id, "name": self.name, "text": self.text, "tags": self.tags, "url": self.url,
                "image": {"id": self.id, "credit": MUSEUM, "license": "",
                          "url": "/" + self.file, "file": self.file, "caption": self.caption,
                          "source": self.source, "original": self.original, "crop": self.crop}}


def _source(data: Path):
    rows = json.loads((data / "catalog.json").read_bytes())
    folder = data / "nmc"
    hashes = {}
    for line in (folder / "SHA256SUMS").read_text("ascii").splitlines():
        digest, name = line.split("  ", 1)
        if name in hashes:
            raise ValueError(f"图片校验清单包含重复路径 {name}")
        hashes[name] = digest
    if is_demo():
        rows = rows[:8]
    if not rows:
        raise ValueError("馆藏档案为空")
    for row in rows:
        if row["museum"] != MUSEUM or not row["images"] or not row["passages"] or not row["parts"]:
            raise ValueError(f"馆藏档案或图片资料不完整 {row['id']}")
        originals = {i["file"]: i["source"] for i in row["images"]}
        for image in [*row["images"], *(p["image"] for p in row["parts"])]:
            name = image["file"]
            path = data / name
            if path.parent != folder or path.resolve().parent != folder or not path.is_file():
                raise ValueError(f"图片路径无效 {path}")
            if hashes.pop(name, None) != sha256(path.read_bytes()).hexdigest():
                raise ValueError(f"图片校验失败 {path}")
        for part in row["parts"]:
            image = part["image"]
            crop = image["crop"]
            if crop is not None:
                original = image["original"]
                if originals.get(original) != image["source"]:
                    raise ValueError(f"裁剪图未关联同件原图 {part['id']}")
                left, top, right, bottom = crop
                with Image.open(data / original) as photo:
                    if not (0 <= left < right <= photo.width and 0 <= top < bottom <= photo.height):
                        raise ValueError(f"裁剪范围无效 {part['id']}")
            elif image["original"] != image["file"]:
                raise ValueError(f"独立照片原图字段异常 {part['id']}")
    if hashes and not is_demo():
        raise ValueError("图片清单与档案不一致")
    return rows


def read_catalog(data=None, runtime=None):
    source = _source(data if data is not None else DATA)
    runtime = catalog_runtime(runtime)
    runtime.mkdir(parents=True, exist_ok=True)
    engine = create_engine("sqlite:///" + (runtime / "catalog.db").as_posix())
    Base.metadata.create_all(engine)
    # Pre-measurement SQLite snapshots have the same stable object IDs.
    with engine.begin() as connection:
        if "measurements" not in {column["name"] for column in inspect(connection).get_columns("artifact")}:
            connection.exec_driver_sql("ALTER TABLE artifact ADD COLUMN measurements JSON NOT NULL DEFAULT '[]'")
            connection.execute(delete(Snapshot))
    digest = sha256(json.dumps(source, ensure_ascii=False).encode()).hexdigest()
    with Session(engine) as db:
        if db.get(Snapshot, digest) is None:
            for table in (Snapshot, Passage, Section, Photo, Artifact):
                db.execute(delete(table))
            for index, item in enumerate(source):
                key = item["id"]
                images, passages, parts = item.pop("images"), item.pop("passages"), item.pop("parts")
                sections = []
                for i, part in enumerate(parts):
                    image = part.pop("image")
                    sections.append(Section(position=i, **part, **image))
                db.add(Artifact(position=index, **item, parts=sections,
                    images=[Photo(id=f"{key}/i/{i}", position=i, **p) for i, p in enumerate(images)],
                    passages=[Passage(id=f"{key}/p/{i}", position=i, **p) for i, p in enumerate(passages)]))
            db.add(Snapshot(fingerprint=digest))
            db.commit()
        records = db.scalars(select(Artifact).order_by(Artifact.position)).all()
    engine.dispose()
    return {a.id: a for a in records}
