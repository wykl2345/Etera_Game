"""Etera_Game 后端入口 —— WS 网关 + 静态资源服务。

用法:
    python backend/main.py                  # 默认 127.0.0.1:8765 (WS) + :8766 (静态)
    python backend/main.py --port 9000 --debug
"""
from __future__ import annotations

import argparse
import logging
import os
import re
import threading
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ws_gateway import serve

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def start_static_server(resources_dir: Path, port: int) -> ThreadingHTTPServer:
    """多线程静态文件服务（resources/ 经 HTTP 提供给前端，支持音频 HTTP 206 Range 与 CORS）。"""

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args: object, **kwargs: object) -> None:
            self._range_bounds: tuple[int, int] | None = None
            super().__init__(*args, directory=str(resources_dir), **kwargs)

        def end_headers(self) -> None:
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

        def send_head(self):  # type: ignore[override]
            self._range_bounds = None
            range_hdr = self.headers.get("Range")
            if not range_hdr:
                return super().send_head()

            path = self.translate_path(self.path)
            if os.path.isdir(path):
                return super().send_head()
            try:
                f = open(path, "rb")
            except OSError:
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return None

            fs = os.fstat(f.fileno())
            size = fs.st_size
            m = _RANGE_RE.match(range_hdr.strip())
            if not m or size == 0:
                f.close()
                return super().send_head()

            start_s, end_s = m.groups()
            if start_s == "" and end_s == "":
                f.close()
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return None
            if start_s == "":
                length = int(end_s)
                start = max(0, size - length)
                end = size - 1
            else:
                start = int(start_s)
                end = int(end_s) if end_s else size - 1
            end = min(end, size - 1)
            if start >= size or start > end:
                f.close()
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return None

            self._range_bounds = (start, end)
            f.seek(start)
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
            self.end_headers()
            return f

        def copyfile(self, source, outputfile) -> None:  # type: ignore[override]
            if self._range_bounds is None:
                super().copyfile(source, outputfile)
                return
            start, end = self._range_bounds
            remaining = end - start + 1
            bufsize = 64 * 1024
            while remaining > 0:
                chunk = source.read(min(bufsize, remaining))
                if not chunk:
                    break
                outputfile.write(chunk)
                remaining -= len(chunk)

        def log_message(self, fmt: str, *args: object) -> None:  # 静默访问日志
            logger.debug("static: " + fmt, *args)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Etera_Game 后端服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket 端口")
    parser.add_argument("--static-port", type=int, default=8766, help="静态资源端口")
    parser.add_argument("--scripts-dir", default="Data/scenarios")
    parser.add_argument("--characters-dir", default="Data/characters")
    parser.add_argument("--resources-dir", default="resources")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    resources_dir = root / args.resources_dir
    resources_dir.mkdir(parents=True, exist_ok=True)
    static = start_static_server(resources_dir, args.static_port)
    logger.info("静态资源服务: http://127.0.0.1:%s (目录 %s)", args.static_port, resources_dir)

    import asyncio

    try:
        asyncio.run(serve(
            host=args.host, port=args.port,
            scripts_dir=str(root / args.scripts_dir),
            characters_dir=str(root / args.characters_dir),
            saves_dir=str(root / "saves"),
            debug_mode=args.debug,
        ))
    except KeyboardInterrupt:
        logger.info("服务停止")
    finally:
        static.shutdown()


if __name__ == "__main__":
    main()
