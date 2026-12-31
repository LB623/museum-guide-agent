"""Optional second pass for new views. This model can only suggest candidates."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

import cv2
import numpy as np
from PIL import Image

import backend
from . import rankings

MODEL = "https://huggingface.co/onnx-community/dinov2-small-ONNX/resolve/main/onnx/model_quantized.onnx"
CHECKSUM = "7cfc69bd1874d20b9dbecdab057f21aeac7b90c2f560bd0fb66af86c78024f62"


def model_path():
    return backend.RUNTIME / "models" / "dinov2-small.onnx"


def verified_model(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != CHECKSUM:
        raise ValueError("DINOv2 文件校验失败，请检查本地模型。")
    return data


def install():
    """Opt-in, fixed public weights only. No request is sent by the server."""
    import httpx
    path = model_path()
    if path.is_file():
        verified_model(path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            with httpx.stream("GET", MODEL, follow_redirects=True, timeout=30) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes(65536):
                    if tmp.tell() + len(chunk) > 25_000_000:
                        raise ValueError("模型尺寸异常。")
                    tmp.write(chunk)
            tmp.close()
            verified_model(temp)
            if not path.exists():
                temp.replace(path)
        finally:
            tmp.close()
            temp.unlink(missing_ok=True)


class SemanticIndex:
    """Image-level cosine similarity. No match here counts as identification."""
    def __init__(self, refs, root, runtime, fingerprint):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        options.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(verified_model(model_path()), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.refs = refs
        cache = runtime / "dinov2.npz"
        version = f"{CHECKSUM}:{fingerprint}"
        if cache.exists():
            with np.load(cache, allow_pickle=False) as saved:
                if saved["version"].item() == version:
                    self.vectors = saved["vectors"]
                    return
        self.vectors = np.stack([self.feature((root / r.file).read_bytes()) for r in refs])
        with NamedTemporaryFile(dir=cache.parent, delete=False) as temp:
            np.savez(temp, version=version, vectors=self.vectors)
        Path(temp.name).replace(cache)

    def feature(self, photo, *, center=False):
        # Decode large originals at reduced JPEG scale to avoid allocating
        # the full color photo for a 224-pixel embedding.
        with Image.open(BytesIO(photo)) as source:
            flag = cv2.IMREAD_REDUCED_COLOR_4 if min(source.size) >= 1600 else cv2.IMREAD_COLOR
        frame = cv2.imdecode(np.frombuffer(photo, np.uint8), flag)
        if center:
            # Reduce the influence of a display case, frame or label around the object.
            h, w = frame.shape[:2]
            frame = frame[h//10:h-h//10, w//10:w-w//10]
        rgb = cv2.resize(frame, (224, 224), interpolation=cv2.INTER_AREA)[:, :, ::-1]
        pixels = (rgb / 255 - [.485, .456, .406]) / [.229, .224, .225]
        batch = pixels.transpose(2, 0, 1)[None].astype(np.float32)
        cls = self.session.run(["last_hidden_state"], {"pixel_values": batch})[0][0, 0]
        return cls / max(np.linalg.norm(cls), 1e-8)

    def suggest(self, photo, *, retry_center=True):
        scores = self.vectors @ self.feature(photo)
        result = self._candidates(scores)
        if retry_center and result[0] == "unmatched" and scores.max() >= .50:
            # A tighter view may support the original leader, never change its identity.
            inner = self._candidates(self.vectors @ self.feature(photo, center=True), center=True)
            if inner[1] and inner[1][0] == self.refs[scores.argmax()].artifact_id:
                return inner
        return result

    def _candidates(self, scores, *, center=False):
        ranked = np.argsort(-scores)
        rankings.record_references("dinov2_center" if center else "dinov2_full", self.refs, ranked, scores)
        best = scores[ranked[0]]
        first = self.refs[ranked[0]].artifact_id
        # A moderately similar scene needs a substantial gap to another object.
        other = next((scores[i] for i in ranked if self.refs[i].artifact_id != first), best)
        if best < .50 or (best < .70 and best - other < .15):
            return "unmatched", [], {}
        parts = {}
        for i in ranked:
            if len(parts) == 3 or best - scores[i] > .07:
                break
            ref = self.refs[i]
            key = ref.artifact_id
            if key in parts:
                continue
            parts[key] = None
            # Multiple details of a single artifact often share colors and
            # motifs. Avoid asserting one when similar details score closely.
            if hasattr(ref, "crop") and scores[i] >= .78:
                rival = next((scores[j] for j in ranked if j != i and self.refs[j].artifact_id == key), -1)
                if scores[i] - rival >= .07:
                    parts[key] = ref.id
        return "confirm", list(parts), parts


if __name__ == "__main__":
    try:
        install()
        print("DINOv2 本地跨视角模型已就绪，重启导览后生效。")
    except Exception as error:
        raise SystemExit(f"未能取得校验通过的模型（{type(error).__name__}）。仍可使用本地特征匹配。") from None
