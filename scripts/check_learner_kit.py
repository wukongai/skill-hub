"""Post-build test for the distributable zip. Uses only the Python standard library."""

import hashlib
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote
import zipfile


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.ids = []

    def handle_starttag(self, name, attrs):
        if "id" in dict(attrs):
            self.ids.append(dict(attrs)["id"])
        if name == "a" and "href" in dict(attrs):
            self.targets.append(dict(attrs)["href"])


def verify(directory):
    (package,) = directory.glob("Skill-Hub-*.zip")
    files = list(directory.glob("*"))
    sums = directory / "SHA256SUMS"
    assert sorted(sums.read_text().splitlines()) == sorted(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}"
        for p in files
        if p.is_file() and p != sums
    )
    root = directory / package.stem
    (wheel,) = root.glob("*.whl")
    for name, flags in (("SkillHub-Windows.bat", ""), ("Practice-Windows.bat", "--practice ")):
        data = (root / name).read_bytes()
        assert data.startswith(b"@echo off\r\n") and b"\n" not in data.replace(b"\r\n", b"")
        body = data.decode("utf-8")
        assert wheel.name in body and hashlib.sha256(wheel.read_bytes()).hexdigest() in body
        assert f"serve {flags}--port 0" in body
        assert all(key in body for key in ("Get-FileHash", "LOCALAPPDATA", "SH_UV_HASH"))
        assert "executionpolicy" not in body.lower() and "runas" not in body.lower()
        assert ("--practice" in body) == bool(flags)
    launcher = root / "打开练习.command"
    assert launcher.stat().st_mode & 0o111
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() in launcher.read_text()
    assert "--practice --port 0" in launcher.read_text()
    subprocess.run(["bash", "-n", launcher], check=True)
    personal = root / "打开我的技能库.command"
    assert personal.stat().st_mode & 0o111
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() in personal.read_text()
    assert "serve --port 0" in personal.read_text()
    assert "--practice" not in personal.read_text()
    for entry in (personal, launcher):
        body = entry.read_text()
        assert "files.pythonhosted.org" in body and "checksum" in body
        assert "uv 校验失败" in body and "runtime-" in body
    assert (root / "source/examples/meeting-notes/SKILL.md").is_file()
    subprocess.run(["bash", "-n", personal], check=True)
    page = (root / "开始使用.html").read_text()
    parser = Links()
    parser.feed(page)
    assert len(set(parser.ids)) == len(parser.ids)
    for target in parser.targets:
        if target.startswith("#"):
            assert unquote(target[1:]) in parser.ids, target
    version = wheel.name.split("-")[1]
    assert package.stem == "Skill-Hub-" + version
    for document in ("README.md", "README.en.md", "docs/distribution.md", "skills/skill-hub/SKILL.md"):
        content = (root / "source" / document).read_text()
        assert f"/download/v{version}/{package.name}" in content, document
        assert "我的笔记" in content and "使用统计" in content, document
    assert parser.targets and all(
        (root / unquote(target)).is_file()
        for target in parser.targets
        if not target.startswith(("https:", "#"))
    )
    for expected in (
        "SkillHub-Windows.bat",
        "Practice-Windows.bat",
        "打开练习.command",
        "打开我的技能库.command",
        "查看与学习",
        "我的笔记",
        "全库使用统计",
        "近 30 天使用次数从多到少",
        "安装管理",
        "健康体检",
        "安装到 Agent 目录",
        "版本记录",
        "查看路径",
        "加入技能库",
        "安装检查",
        "调用未验证",
        "脱敏导出",
        "安装到…",
        "添加项目目录",
        "预览安装",
        wheel.name,
        "独立练习",
        "确认安装",
        "确认撤销",
        "Claude Code",
        "Codex",
    ):
        assert expected in page
    with zipfile.ZipFile(package) as archive:
        assert not archive.testzip()
        assert (
            archive.getinfo(package.stem + "/打开练习.command").external_attr >> 16
            & 0o111
        )
        assert (
            archive.getinfo(package.stem + "/" + personal.name).external_attr >> 16
            & 0o111
        )
        assert archive.read(package.stem + "/" + wheel.name) == wheel.read_bytes()
        names = set()
        for item in archive.namelist():
            rel = Path(item).relative_to(package.stem)
            assert ".." not in rel.parts and not rel.is_absolute()
            assert not set(rel.parts) & {
                ".git",
                ".venv",
                ".skillhub",
                ".agents",
                ".claude",
                "__pycache__",
            }
            assert rel.name != "state.yaml" and not rel.name.startswith(".env")
            assert archive.read(item) == (root / rel).read_bytes()
            names.add(item)
        assert len(names) == len(archive.namelist())
    print(
        f"Package OK: {len(names)} files, {len(parser.targets)} links, launch script and checksums."
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
