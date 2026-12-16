"""Assemble an allowlisted export plus its built wheel into a local learner package.

Usage: python3 scripts/build_learner_kit.py EXPORTED_SOURCE NEW_DIRECTORY
The build machine needs markdown-it-py. The installed application does not.
"""

import hashlib
import re
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launchers(root, wheel):
    template = Path(__file__).with_name("learner-launcher.sh").read_text()
    windows = (
        Path(__file__).with_name("learner-windows.bat.in").read_text(encoding="utf-8")
    )
    for name, label, flags in (
        ("打开我的技能库", "本机管理", ""),
        ("打开练习", "独立练习", "--practice "),
    ):
        body = (
            template.replace("@WHEEL@", wheel.name)
            .replace("@HASH@", sha(wheel))
            .replace("@MODE@", label)
            .replace("@FLAGS@", flags)
        )
        command = root / (name + ".command")
        command.write_text(body, encoding="utf-8")
        command.chmod(0o755)
        script = root / ("Practice-Windows.bat" if flags else "SkillHub-Windows.bat")
        batch = (
            windows.replace("@WHEEL@", wheel.name)
            .replace("@HASH@", sha(wheel))
            .replace("@MODE@", label)
            .replace("@FLAGS@", flags)
        )
        script.write_bytes(batch.replace("\n", "\r\n").encode("utf-8"))


def build(source, out):
    from markdown_it import MarkdownIt

    if out.exists():
        raise FileExistsError("请使用新的打包目录。")
    (wheel,) = (source / "dist").glob("agent_skill_hub-*-py3-none-any.whl")
    version = wheel.name.split("-")[1]
    if not all(c.isalnum() or c == "." for c in version):
        raise ValueError("版本号不正确。")
    subprocess.run(
        [sys.executable, "-B", "scripts/check-release.py"], check=True, cwd=source
    )
    root = out / ("Skill-Hub-" + version)
    root.mkdir(parents=True)
    classroom = "skills/skill-hub/assets/skill-hub-classroom.html"
    members = (
        (source / "scripts/kit-files.txt").read_text(encoding="utf-8").splitlines()
    )
    if not members or sorted(set(members)) != members:
        raise ValueError("发布清单为空、重复或未排序。")
    for name in members:
        rel = Path(name)
        if (
            rel.is_absolute()
            or "\\" in name
            or ":" in name
            or ".." in rel.parts
            or any(
                part.startswith((".env", ".git/"))
                or part in {".git", ".venv", ".skillhub", "state.yaml", "__pycache__"}
                for part in rel.parts
            )
        ):
            raise ValueError(name)
        src = source / name
        if not src.is_file() or src.resolve() != src:
            raise ValueError(name)
        target = root / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
    shutil.copyfile(wheel, root / wheel.name)
    launchers(root, wheel)
    doc = (source / "docs/distribution.md").read_text()
    doc = (
        doc.replace("](../README.md)", "](source/README.md)")
        .replace("](local.md)", "](source/docs/local.md)")
        .replace("](classroom.md)", "](source/docs/classroom.md)")
    )
    # Keep in-page help links usable in the offline, script-free manual.
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse(doc)
    anchors = {"manual"}
    for i, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        title = tokens[i + 1].content.strip().lower()
        slug = re.sub(r"[^\w -]", "", title).replace(" ", "-")
        anchor = slug
        suffix = 0
        while anchor in anchors:
            suffix += 1
            anchor = f"{slug}-{suffix}"
        anchors.add(anchor)
        token.attrSet("id", anchor)
    html = md.renderer.render(tokens, md.options, {})
    cover = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Skill Hub · 学员使用手册</title>
<style>
*{box-sizing:border-box} body{margin:0;background:#f4f7f3;color:#183e35;font:16px/1.8 -apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif}
main{max-width:940px;margin:3vw auto;padding:0 16px}section,article{padding:clamp(20px,4vw,48px);border-radius:18px}
section{color:#ecfaec;background:#15483c}article{margin-top:18px;background:white;border:1px solid #e0ebe4;overflow-wrap:anywhere}
article>:first-child{margin-top:0}small{font-weight:600;color:#d8f5ab;letter-spacing:1.5px}
a{color:#11604b;text-underline-offset:4px}section a{color:#dcf6b3}
h1,h2,h3{line-height:1.35;margin:1.55em 0 .45em}h1{font-size:clamp(23px,3vw,30px)}
strong.title{display:block;font-size:clamp(26px,4vw,38px);line-height:1.4;margin-top:12px}
pre,code{font:14px/1.7 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
pre{padding:16px 20px;color:#d7f9c4;background:#143e34;border-radius:12px}
li+li{margin-top:10px}table{border-collapse:collapse;width:100%}
td,th{text-align:left;border:1px solid #d8e8e0;padding:10px;vertical-align:top}th{background:#eef7ef}
</style><main>
<section><small>SKILL HUB　/　训练营　·　VERSION_HERE</small>
<strong class="title">第一次打开 Skill Hub</strong>
<p>完整解压后，回到这个文件夹。Windows 双击 <b>SkillHub-Windows.bat</b>，Mac 双击 <b>打开我的技能库.command</b>，Linux 在该目录运行 <code>bash 打开我的技能库.command</code>。</p>
<p>首次请联网。缺少运行工具时核对下载提示，按回车继续或输入 n 取消。浏览器打开后，右上角应显示「本机管理」。以后仍用同一文件打开。</p>
<p>只想练习安装与撤销时，Windows 双击 <b>Practice-Windows.bat</b>，Mac 双击 <b>打开练习.command</b>，Linux 执行 <code>bash 打开练习.command</code>，确认右上角显示「独立练习」。</p>
<a href="#manual">启动遇到问题与完整指南 ↓</a>　<a href="source/CLASSROOM_HERE">离线课堂示例</a>
</section><article id="manual">"""
    (root / "开始使用.html").write_text(
        cover.replace("VERSION_HERE", version).replace("CLASSROOM_HERE", classroom)
        + html
        + "</article></main></html>",
        encoding="utf-8",
    )
    with zipfile.ZipFile(
        out / (root.name + ".zip"), "x", compression=zipfile.ZIP_DEFLATED
    ) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(out))
    files = sorted(p for p in out.iterdir() if p.is_file())
    (out / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in files))
    print("Created", root.name)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
