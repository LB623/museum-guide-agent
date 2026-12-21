"""河南博物院多模态导览服务。"""
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATA = ROOT / "data"
RUNTIME = ROOT / "runtime"
