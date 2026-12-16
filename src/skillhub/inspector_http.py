"""Isolated loopback service for read-only snapshots."""

from __future__ import annotations

import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .inspector import demo_report, inspect_skills, options


def handler_for(root, project=None, *, home=None):
    home = (home or Path.home()).resolve()
    project = project.expanduser().resolve() if project else None
    web = Path(__file__).parent / "web"
    jobs = {}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, value, status=200, mime="application/json"):
            body = (
                value
                if isinstance(value, bytes)
                else json.dumps(value, ensure_ascii=False).encode()
            )
            try:
                self.send_response(status)
                self.send_header("Content-Type", mime + "; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
                )
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def local(self):
            host = self.headers.get("Host")
            port = self.server.server_port
            return host in {
                f"127.0.0.1:{port}",
                f"localhost:{port}",
            } and self.headers.get("Origin") in (None, "http://" + host)

        def do_GET(self):
            if not self.local():
                return self.reply({}, 403)
            pages = {
                "/": ("inspect.html", "text/html"),
                "/inspect.js": ("inspect.js", "text/javascript"),
                "/report.js": ("report.js", "text/javascript"),
                "/inspect.css": ("inspect.css", "text/css"),
            }
            if self.path in pages:
                name, mime = pages[self.path]
                return self.reply((web / name).read_bytes(), mime=mime)
            if self.path == "/api/options":
                return self.reply(options(root, project, home))
            if self.path == "/api/demo":
                return self.reply(demo_report())
            self.reply({}, 404)

        def do_POST(self):
            if not self.local():
                return self.reply({}, 403)
            if self.path not in ("/api/scan", "/api/cancel"):
                return self.reply({}, 404)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if (
                    not 0 < size <= 8192
                    or self.headers.get_content_type() != "application/json"
                ):
                    raise ValueError()
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError()
                key = data.pop("job", "single")
                if not isinstance(key, str) or not re.fullmatch(
                    r"[a-zA-Z0-9-]{1,64}", key
                ):
                    raise ValueError()
                if self.path == "/api/cancel":
                    with lock:
                        if key in jobs:
                            jobs[key].set()
                    return self.reply({"cancelled": True})
                if (
                    set(data) - {"adapters", "scopes", "plugins"}
                    or not data.get("scopes")
                    or not data.get("adapters")
                ):
                    raise ValueError()
                event = threading.Event()
                with lock:
                    if key in jobs or len(jobs) >= 4:
                        return self.reply({"error": "检测正在进行，请稍后重试"}, 409)
                    jobs[key] = event
                try:
                    result = inspect_skills(
                        root, project, home=home, cancelled=event.is_set, **data
                    )
                finally:
                    with lock:
                        jobs.pop(key, None)
                self.reply(result)
            except InterruptedError:
                self.reply({"error": "已取消"}, 409)
            except (TypeError, ValueError, RecursionError):
                self.reply({"error": "请检查选择的范围和 Agent"}, 400)
            except (SystemExit, RuntimeError, OSError, AttributeError):
                self.reply({"error": "读取失败，请核对目录与配置"}, 500)

    return Handler


def serve_inspector(root, project, port, open_browser, *, demo=False):
    with ThreadingHTTPServer(("127.0.0.1", port), handler_for(root, project)) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        if demo:
            url += "#demo"
        print(f"Skill Hub 只读盘点 {url}", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
