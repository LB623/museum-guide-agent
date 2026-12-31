"""Offline retrieval of objects and annotated details using local SIFT features."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from zipfile import BadZipFile

import cv2
import numpy as np

from . import DATA, catalog_runtime, rankings

# Cache only derived reference features, never a visitor's photo.
VERSION = f"nmc-sift-2:{cv2.__version__}"


def _gray(content):
    image = cv2.imdecode(np.frombuffer(content, np.uint8),
                         cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION)
    if image is None:
        raise ValueError("无法读取参考图")
    return image


def _features(image):
    scale = min(1.0, 768 / max(image.shape))
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sift = cv2.SIFT_create(nfeatures=800, contrastThreshold=.018)
    keys, descriptors = sift.detectAndCompute(image, None)
    points = np.array([p.pt for p in keys], np.float32).reshape((-1, 2)) / scale
    if descriptors is None:
        descriptors = np.empty((0, 128), np.float32)
    return points, descriptors


def _thumbnail(image):
    return cv2.resize(image, (40, 40), interpolation=cv2.INTER_AREA).astype(np.float32)


def _load_features(refs, root, runtime):
    path = runtime / "features.npz"
    digest = sha256(VERSION.encode())
    for ref in refs:
        digest.update(ref.file.encode())
        digest.update(sha256((root / ref.file).read_bytes()).digest())
    fingerprint = digest.hexdigest()
    fields = ("sizes", "thumbs", "offsets", "points", "descriptors")
    try:
        with np.load(path, allow_pickle=False) as saved:
            if saved["fingerprint"].item() == fingerprint:
                return fingerprint, tuple(saved[k] for k in fields)
    except (OSError, ValueError, KeyError, BadZipFile, EOFError):
        pass
    sizes, thumbs, offsets, points, descriptors = [], [], [0], [], []
    for ref in refs:
        image = _gray((root / ref.file).read_bytes())
        xys, desc = _features(image)
        sizes.append(image.shape[::-1])
        thumbs.append(_thumbnail(image))
        offsets.append(offsets[-1] + len(xys))
        points.append(xys)
        descriptors.append(desc.astype(np.uint8))
    data = np.array(sizes), np.array(thumbs), np.array(offsets), np.vstack(points), np.vstack(descriptors)
    runtime.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=runtime, delete=False) as temp:
        np.savez(temp, fingerprint=fingerprint, **dict(zip(fields, data)))
    Path(temp.name).replace(path)
    return fingerprint, data


@dataclass
class Hit:
    key: str
    part: str | None
    inliers: int
    direct: bool


@dataclass
class LocalResult:
    status: str
    keys: list[str]
    parts: dict[str, str | None]
    semantic_only: bool = False


class LocalIndex:
    def __init__(self, records, root=DATA, runtime=None, *, legacy_evaluation=False):
        cv2.setNumThreads(3)
        self.records = records
        self.refs = [ref for a in records.values() for ref in [*a.images, *a.parts]]
        directory = catalog_runtime(runtime)
        fingerprint, features = _load_features(self.refs, root, directory)
        self.sizes, self.thumbs, offsets, points, desc = features
        self.by_file = {r.file: i for i, r in enumerate(self.refs)}
        self.xys = points
        self.lock = Lock()
        self.matcher = None
        if len(desc) >= 6:
            # One pooled index avoids retaining a second float descriptor
            # matrix per image. The offsets also cover textureless photos.
            self.ids = np.repeat(np.arange(len(self.refs)), np.diff(offsets))
            self.matcher = cv2.flann.Index(desc.astype(np.float32), dict(algorithm=1, trees=3))
        del features, desc
        self.semantic = None
        self.legacy_evaluation = legacy_evaluation
        # Never download a model at startup. Use verified local weights if installed.
        from .semantic import SemanticIndex, model_path
        if model_path().is_file():
            try:
                self.semantic = SemanticIndex(self.refs, root, directory, fingerprint)
            except Exception as exc:
                logging.warning("跨视角候选索引暂不可用，保留局部特征识别。%s", type(exc).__name__)

    def _duplicate(self, image):
        # Require both layout and contrast. Blank or nearly uniform frames must
        # not pass this shortcut even when a reference contains empty space.
        thumb = _thumbnail(image)
        if thumb.std() < 9:
            return None
        errors = np.sqrt(np.mean((self.thumbs - thumb)**2, axis=(1, 2)))
        ratio = self.sizes[:, 0] / self.sizes[:, 1] * image.shape[0] / image.shape[1]
        errors[np.abs(1 - ratio) > .035] = np.inf
        ranked = np.argsort(errors)
        rankings.record_references("thumbnail_rmse", self.refs, ranked, errors)
        i, j = ranked[:2]
        if errors[i] > min(5, thumb.std() * .12) or errors[j] < errors[i] + 3:
            return None
        ref = self.refs[i]
        return ref.artifact_id, ref.id if hasattr(ref, "crop") else None

    def _region(self, i, frame):
        """Project the query into the original, even for overlapping annotations."""
        ref = self.refs[i]
        a = self.records[ref.artifact_id]
        original = getattr(ref, "original", ref.file)
        if getattr(ref, "crop", None):
            left, top, right, bottom = ref.crop
            frame = frame * [right-left, bottom-top] / self.sizes[i] + [left, top]
        elif hasattr(ref, "crop"):  # separately photographed detail
            return ref.id
        # A tilted crop's axis-aligned bounding box includes pixels outside the
        # query, which can favor a larger neighboring annotation.
        frame = np.asarray(frame, dtype=np.float32)
        center = frame.mean(axis=0)
        area = cv2.contourArea(frame)
        whole = np.prod(self.sizes[self.by_file[original]])
        if not 0 < area <= .75 * whole:
            return None
        scores = []
        for p in a.parts:
            if p.original != original or not p.crop:
                continue
            x1, y1, x2, y2 = p.crop
            if not (x1 <= center[0] <= x2 and y1 <= center[1] <= y2):
                continue
            box = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], np.float32)
            overlap, _ = cv2.intersectConvexConvex(frame, box)
            if overlap > .48 * area:
                scores.append((overlap / (area+(x2-x1)*(y2-y1)-overlap), p.id))
        scores.sort(reverse=True)
        if not scores or (len(scores) > 1 and scores[1][0] > .9 * scores[0][0]):
            return None
        return scores[0][1]

    def _verify(self, i, matches, points, shape):
        """Require spatially distributed, geometrically consistent votes."""
        if len(matches) < 6:
            return None
        query = points[[q for _, q in matches.values()]]
        ref = self.xys[list(matches)]
        matrix, mask = cv2.estimateAffinePartial2D(
            ref, query, method=cv2.RANSAC, ransacReprojThreshold=max(3, max(shape)*.009))
        if matrix is None or np.linalg.det(matrix[:, :2]) < 1e-6:
            return None
        good = mask.ravel().astype(bool)
        count = len(np.unique(query[good].round(), axis=0))
        if count < 6 or good.mean() < .18:
            return None
        w, h = shape[::-1]
        spread = cv2.contourArea(cv2.convexHull(query[good])) / (w * h)
        if spread < .004:
            return None
        corners = np.array([[[0, 0], [w, 0], [w, h], [0, h]]], np.float32)
        frame = cv2.transform(corners, cv2.invertAffineTransform(matrix))[0]
        direct = count >= 13 and good.mean() >= .38 and spread >= .02
        return Hit(self.refs[i].artifact_id, self._region(i, frame), count, direct)

    def recognize(self, photo) -> LocalResult:
        # Serialize the memory-heavy scale pyramid and the shared FLANN object.
        with self.lock:
            return self._recognize(photo)

    def _suggest(self, photo):
        if self.semantic:
            try:
                suggestion = self.semantic.suggest(photo, retry_center=not self.legacy_evaluation)
                return LocalResult(*suggestion, semantic_only=True)
            except Exception as exc:
                logging.warning("本次跨视角检索不可用。%s", type(exc).__name__)
        return LocalResult("unmatched", [], {})

    def _recognize(self, photo):
        image = _gray(photo)
        duplicate = self._duplicate(image)
        if duplicate:
            key, part = duplicate
            return LocalResult("matched", [key], {key: part})
        if image.std() < 5:
            return LocalResult("unmatched", [], {})
        if self.matcher is None:
            return self._suggest(photo)
        points, desc = _features(image)
        if len(desc) < 6:
            return self._suggest(photo)
        neighbors, distances = self.matcher.knnSearch(desc, 6, params={"checks": 64})
        votes = defaultdict(dict)
        for q, (group, squared) in enumerate(zip(neighbors, distances)):
            # A single feature may occur on the whole and several crops of
            # the same artifact. Only compare it against an unrelated object.
            key = self.refs[self.ids[group[0]]].artifact_id
            limit = next((d for j, d in zip(group, squared) if self.refs[self.ids[j]].artifact_id != key),
                         squared[-1])
            for j, d in zip(group, squared):
                if d >= .79**2 * limit:
                    break
                by_feature = votes[self.ids[j]]
                if j not in by_feature or d < by_feature[j][0]:
                    by_feature[j] = (d, q)
        trace = rankings.capture.get()
        if trace is not None:
            counts = {i: len(matches) for i, matches in votes.items()}
            rankings.record_references("sift_votes", self.refs, sorted(counts, key=counts.get, reverse=True), counts)
        best = {}
        for i, matches in votes.items():
            hit = self._verify(i, matches, points, image.shape)
            if hit and (hit.key not in best or hit.inliers > best[hit.key].inliers):
                best[hit.key] = hit
        hits = sorted(best.values(), key=lambda h: -h.inliers)
        if trace is not None:
            trace["sift_inliers"] = [
                dict(artifact_id=h.key, part_id=h.part, score=h.inliers, direct=bool(h.direct))
                for h in hits[:rankings.TOP_K]
            ]
        if not hits:
            return self._suggest(photo)
        close = [h for h in hits[:3] if h.inliers >= .55 * hits[0].inliers]
        status = "matched" if len(close) == 1 and hits[0].direct else "confirm"
        return LocalResult(status, [h.key for h in close], {h.key: h.part for h in close})
