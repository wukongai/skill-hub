"""Capture the actual extracted folder via the standard local directory index."""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright


def capture(folder, dest):
    assert folder.name.startswith("Skill-Hub-")
    class Index(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/" + folder.name + "/":
                self.send_error(404)
                return
            with self.list_directory(str(folder)) as listing:
                self.copyfile(listing, self.wfile)

        def do_HEAD(self):
            self.send_error(405)

    with ThreadingHTTPServer(("127.0.0.1", 0), Index) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as browser_api:
                browser = browser_api.chromium.launch(headless=True)
                page = browser.new_page(
                    viewport={"width": 930, "height": 500},
                    device_scale_factor=2,
                    locale="zh-CN",
                )
                page.goto("http://127.0.0.1:%s/%s/" % (server.server_port, folder.name))
                for filename in (
                    "SkillHub-Windows.bat",
                    "Practice-Windows.bat",
                    "打开我的技能库.command",
                    "打开练习.command",
                    "开始使用.html",
                ):
                    assert page.get_by_text(filename, exact=True).count() == 1
                page.add_style_tag(
                    content="body{font:20px/1.9 system-ui;margin:30px} h1{font-size:23px}"
                )
                page.screenshot(path=str(dest), full_page=True)
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    capture(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
