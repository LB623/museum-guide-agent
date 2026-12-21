"""中国国家博物馆多模态导览服务。"""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
MUSEUM = "中国国家博物馆"
CATALOG_VERSION = "nmc-v1"
DATA = ROOT / "data" / "nmc"
RUNTIME = ROOT / "runtime"


def is_demo() -> bool:
    return os.getenv("NMC_DEMO", "").strip() == "1"


def catalog_runtime(root: Path | None = None) -> Path:
    """Only catalog and vector storage vary by mode. Credentials remain shared."""
    root = root if root is not None else RUNTIME
    return root / CATALOG_VERSION / ("demo" if is_demo() else "full")
