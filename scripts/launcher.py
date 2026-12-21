"""Windows 演示入口。启动和维护互斥，浏览器只在服务就绪后打开。"""

import argparse
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}/"


def is_gallery(demo: bool = False) -> bool:
    """直连回环地址，避免通过系统代理探测本机页面。"""
    conn = HTTPConnection(HOST, PORT, timeout=2)
    try:
        conn.request("GET", "/api/status")
        response = conn.getresponse()
        if response.status != 200:
            return False
        data = json.loads(response.read(8192))
        valid = (
            isinstance(data, dict)
            and {"count", "images", "passages", "models"} <= data.keys()
            and isinstance(data.get("configured"), dict)
            and {"embedding", "chat"} <= data["configured"].keys()
        )
        from backend import CATALOG_VERSION
        if valid and (data.get("version") != CATALOG_VERSION or data.get("mode") != ("demo" if demo else "full")):
            raise SystemExit("当前运行的是另一模式或旧版导览，请先在原窗口按 Ctrl+C 停止服务。")
        return valid
    except (OSError, HTTPException, ValueError):
        return False
    finally:
        conn.close()


def show_url(open_browser: bool) -> None:
    print(f"导览地址  {URL}", flush=True)
    if open_browser:
        try:
            if webbrowser.open(URL, new=2):
                return
        except (OSError, webbrowser.Error):
            pass
        print("未能自动打开浏览器，请手动访问上面的导览地址。")


def serve(sock: socket.socket, open_browser: bool, demo: bool = False) -> int:
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("未找到网页构建结果。请先运行「安装环境.cmd」。")
    if not (ROOT / "data/nmc/catalog.json").is_file():
        raise SystemExit("缺少 data/nmc/catalog.json，请检查馆藏档案。")
    if not (ROOT / "data/nmc/images").is_dir():
        raise SystemExit("缺少国博图库，请用 scripts/restore_images.py 恢复获准使用的图片。")
    try:
        import uvicorn
        from backend.main import app
    except ImportError:
        raise SystemExit("后端依赖不完整。请运行「安装环境.cmd」后重试。") from None

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                print("导览已启动。请保留此窗口，按 Ctrl+C 停止服务。")
                show_url(open_browser)

    config = uvicorn.Config(app, host=HOST, port=PORT, workers=1, access_log=False)
    server = LocalServer(config)
    server.run(sockets=[sock])
    return 0 if server.started else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="中国国家博物馆智能导览")
    parser.add_argument("action", choices=("start", "index"))
    parser.add_argument("--no-browser", action="store_true", help="启动时不自动打开浏览器")
    parser.add_argument("--demo", action="store_true", help="使用随项目提供的精简图库及独立索引")
    args = parser.parse_args()
    if args.demo:
        os.environ["NMC_DEMO"] = "1"
    sys.path.insert(0, str(ROOT))
    try:
        from backend import is_demo
    except ImportError:
        raise SystemExit("后端依赖不完整。请运行「安装环境.cmd」后重试。") from None
    demo = is_demo()
    print("精简导览" if demo else "完整导览", flush=True)
    # 先占用回环端口再读取 Qdrant，防止双击两次或在建库时启动第二个进程。
    with socket.socket() as sock:
        if os.name != "nt":
            # Allow a quick mode switch after the previous process closed its listener.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, PORT))
        except OSError:
            if not is_gallery(demo):
                raise SystemExit(f"端口 {PORT} 不可用。请检查是否正在启动、更新索引或被其他程序占用。") from None
            if args.action == "index":
                raise SystemExit("导览正在运行，请在服务窗口按 Ctrl+C 停止后再更新索引。") from None
            print("导览已在运行，继续使用现有服务。")
            show_url(not args.no_browser)
            return 0
        if args.action == "index":
            print("正在更新本地索引。新增或变更的图片和段落将发往百炼，可能产生 API 费用。", flush=True)
            command = [sys.executable, "-m", "backend.index"]
            if demo:
                command.append("--demo")
            return subprocess.run(command, cwd=ROOT).returncode
        return serve(sock, not args.no_browser, demo)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("操作已停止。")
        sys.exit(130 if "index" in sys.argv else 0)
