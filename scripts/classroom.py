"""Render a self-contained teaching artifact from the same UI and demo fixture."""

from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from skillhub.inspector import demo_report  # noqa: E402


def build():
    web = ROOT / "src/skillhub/web"
    page = (web / "inspect.html").read_text(encoding="utf-8")
    style = (web / "inspect.css").read_text(encoding="utf-8")
    script = "\n".join(
        (web / name).read_text(encoding="utf-8") for name in ("report.js", "inspect.js")
    )
    data = demo_report()
    data["id"] = "classroom-v1"
    payload = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
    head = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'">"""
    marker = '<link rel="stylesheet" href="/inspect.css"><script defer src="/report.js"></script><script defer src="/inspect.js"></script>'
    if marker not in page or "</script" in script.lower():
        raise ValueError("Check classroom template")
    page = page.replace(marker, head + "<style>" + style + "</style>")
    page = page.replace("Skill Hub · 资产盘点", "Skill Hub · 离线课堂")
    page = page.replace(
        "</body>",
        "<script>window.SKILLHUB_LESSON="
        + payload
        + ";</script>\n<script>"
        + script
        + "</script></body>",
    )
    return page.encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    dest = ROOT / "skills/skill-hub/assets/skill-hub-classroom.html"
    content = build()
    if args.check:
        if dest.read_bytes() != content:
            raise SystemExit("Classroom out of sync. Run python scripts/classroom.py")
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    print("Classroom OK")
