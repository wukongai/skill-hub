#!/usr/bin/env python3
"""skillhub 验收测试脚本(自包含,一键运行)。

逐条对照 spec 验收标准,跑真实的 apply/doctor/diff/status 流程,输出 PASS/FAIL 报告。
任何人任何时候运行它,就能确认软件是否达到开发要求。

用法:
    python3 scripts/acceptance.py

不需要先 pip install(脚本自己把 src/ 加进 import 路径)。
退出码:全部通过 0,有失败 1。
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
from pathlib import Path

# 让脚本不依赖 pip install 就能 import skillhub
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from skillhub.cli import main  # noqa: E402
from skillhub.config import load_state  # noqa: E402


SKILLS = {"skill-a": "技能甲", "skill-b": "技能乙", "skill-c": "技能丙"}


def build_env(tmp: Path) -> dict[str, Path]:
    """在临时目录搭一个迷你 hub:registry(3 skill)+ 2 adapter + 2 profile + 假项目。"""
    hub = tmp / "hub"
    (hub / "profiles").mkdir(parents=True)
    (hub / "adapters").mkdir()
    sources = tmp / "sources"

    reg = ["skills:"]
    for key, name in SKILLS.items():
        d = sources / name
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
        reg += [f"  {key}:", f"    display_name: {name}", f"    source: {d}"]
    (hub / "registry.yaml").write_text("\n".join(reg) + "\n", encoding="utf-8")

    (hub / "adapters" / "codex.yaml").write_text(
        "name: codex\nentrypoint: .agents/skills\n", encoding="utf-8"
    )
    (hub / "adapters" / "claude-code.yaml").write_text(
        "name: claude-code\nentrypoint: .claude/skills\n", encoding="utf-8"
    )
    (hub / "profiles" / "writing.yaml").write_text(
        "name: writing\nadapters: [codex, claude-code]\nenable:\n  - skill-a\n  - skill-b\n",
        encoding="utf-8",
    )
    (hub / "profiles" / "solo.yaml").write_text(
        "name: solo\nadapters: [codex, claude-code]\nenable:\n  - skill-a\n",
        encoding="utf-8",
    )
    (tmp / "project").mkdir()
    return {"hub": hub, "sources": sources, "project": tmp / "project", "tmp": tmp}


def run_cmd(hub: Path, *argv: str) -> tuple[int, str]:
    """跑一条 skillhub 命令,返回 (退出码, 合并的输出文本)。"""
    buf = io.StringIO()
    code = 0
    try:
        with contextlib.redirect_stdout(buf):
            ret = main(["--root", str(hub), *argv])
        code = ret if isinstance(ret, int) else 0
    except SystemExit as exc:
        if isinstance(exc.code, int):
            code = exc.code
        else:
            code = 1
            buf.write(str(exc.code))
    return code, buf.getvalue()


CHECKS: list[tuple[str, str, object]] = []


def check(version: str, desc: str):
    def deco(fn):
        CHECKS.append((version, desc, fn))
        return fn
    return deco


def link(env, adapter_dir, name):
    return env["project"] / adapter_dir / name


# ---- v0.1 分发 ----

@check("v0.1", "apply 在两端入口创建正确 symlink,且能读到 SKILL.md")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    for ad in (".agents/skills", ".claude/skills"):
        for name in ("技能甲", "技能乙"):
            d = link(env, ad, name)
            if not (d.is_symlink() and d.resolve() == (env["sources"] / name).resolve()):
                return False
            if not (d / "SKILL.md").read_text(encoding="utf-8").startswith(f"# {name}"):
                return False
    return True


@check("v0.1", "重复 apply 幂等(第二次零动作)")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    code, out = run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    return code == 0 and "linked" not in out and "ok" in out


@check("v0.1", "apply 拒绝覆盖真实目录,且预检拦截不留半成品")
def _(env):
    blocker = link(env, ".claude/skills", "技能甲")
    blocker.mkdir(parents=True)
    (blocker / "真.md").write_text("x", encoding="utf-8")
    code, out = run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    return (
        code == 1
        and "拒绝覆盖" in out
        and (blocker / "真.md").exists()
        and not (env["project"] / ".agents" / "skills").exists()
    )


@check("v0.1", "--dry-run 零写入")
def _(env):
    code, out = run_cmd(
        env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]), "--dry-run"
    )
    return code == 0 and "link" in out and not (env["project"] / ".claude").exists()


@check("v0.1", "apply 自动修复指向错误的 symlink(relink)")
def _(env):
    wrong = env["tmp"] / "elsewhere"
    wrong.mkdir()
    d = link(env, ".claude/skills", "技能甲")
    d.parent.mkdir(parents=True)
    d.symlink_to(wrong)
    _, out = run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    return "relinked" in out and d.resolve() == (env["sources"] / "技能甲").resolve()


@check("v0.1", "profile 引用未知 skill 时报错并列出可用 key")
def _(env):
    (env["hub"] / "profiles" / "bad.yaml").write_text(
        "name: bad\nadapters: [codex]\nenable:\n  - no-such\n", encoding="utf-8"
    )
    code, out = run_cmd(env["hub"], "apply", "--profile", "bad", "--project", str(env["project"]))
    return code == 1 and "skill-a" in out


@check("v0.1", "全局档位:把 HOME 当项目 apply 行为一致")
def _(env):
    home = env["tmp"] / "fake-home"
    home.mkdir()
    code, _ = run_cmd(env["hub"], "apply", "--profile", "solo", "--project", str(home))
    d = home / ".claude" / "skills" / "技能甲"
    return code == 0 and d.is_symlink()


@check("v0.1", "doctor 健康项目:0 broken 退出 0")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    code, out = run_cmd(env["hub"], "doctor", "--project", str(env["project"]))
    return code == 0 and "0 broken, 0 foreign" in out


@check("v0.1", "doctor 删 source 后报 broken 退出 1")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    src = env["sources"] / "技能乙"
    (src / "SKILL.md").unlink()
    src.rmdir()
    code, out = run_cmd(env["hub"], "doctor", "--project", str(env["project"]))
    return code == 1 and "broken" in out


@check("v0.1", "doctor 指向 registry 外报 foreign 但退出 0")
def _(env):
    outside = env["tmp"] / "outside"
    outside.mkdir()
    d = link(env, ".claude/skills", "本地skill")
    d.parent.mkdir(parents=True)
    d.symlink_to(outside)
    code, out = run_cmd(env["hub"], "doctor", "--project", str(env["project"]))
    return code == 0 and "foreign" in out


@check("v0.1", "diff 未 apply 报 missing 退出 1,apply 后退出 0")
def _(env):
    code1, out1 = run_cmd(env["hub"], "diff", "--profile", "writing", "--project", str(env["project"]))
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    code2, out2 = run_cmd(env["hub"], "diff", "--profile", "writing", "--project", str(env["project"]))
    return code1 == 1 and "missing" in out1 and code2 == 0 and "ok" in out2


@check("v0.1", "diff 报 extra(项目多装了 profile 外的 skill)")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    code, out = run_cmd(env["hub"], "diff", "--profile", "solo", "--project", str(env["project"]))
    return code == 1 and "extra" in out and "skill-b" in out


@check("v0.1", "diff 不把 foreign 误报为 extra")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "solo", "--project", str(env["project"]))
    outside = env["tmp"] / "outside2"
    outside.mkdir()
    link(env, ".claude/skills", "外来").symlink_to(outside)
    code, out = run_cmd(env["hub"], "diff", "--profile", "solo", "--project", str(env["project"]))
    return code == 0 and "extra" not in out


@check("v0.1", "list 列出所有 skill;list --profiles 列出所有 profile")
def _(env):
    _, out1 = run_cmd(env["hub"], "list")
    _, out2 = run_cmd(env["hub"], "list", "--profiles")
    return all(n in out1 for n in SKILLS.values()) and "writing" in out2 and "solo" in out2


# ---- v0.2 可视化 ----

@check("v0.2", "apply 成功后项目+profile 进中心台账")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    st = load_state(env["hub"])
    key = str(env["project"].resolve())
    return key in st["projects"] and st["projects"][key]["profiles"] == ["writing"]


@check("v0.2", "--dry-run 与 --no-track 都不写台账")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]), "--dry-run")
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]), "--no-track")
    return load_state(env["hub"])["projects"] == {}


@check("v0.2", "同项目重复 apply 同 profile,台账去重")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    key = str(env["project"].resolve())
    return load_state(env["hub"])["projects"][key]["profiles"] == ["writing"]


@check("v0.2", "空台账 status:退出 0 + 提示")
def _(env):
    code, out = run_cmd(env["hub"], "status")
    return code == 0 and "台账为空" in out


@check("v0.2", "status 健康项目:退出 0,矩阵含项目名与 profile")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    code, out = run_cmd(env["hub"], "status")
    return code == 0 and env["project"].name in out and "writing" in out


@check("v0.2", "status 删 source 后健康列报 broken 退出 1")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    src = env["sources"] / "技能甲"
    (src / "SKILL.md").unlink()
    src.rmdir()
    code, out = run_cmd(env["hub"], "status")
    return code == 1 and "broken" in out


@check("v0.2", "status 删 link 后漂移列报 missing 退出 1")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    link(env, ".claude/skills", "技能甲").unlink()
    code, out = run_cmd(env["hub"], "status")
    return code == 1 and "missing" in out


@check("v0.2", "status --board 生成带 frontmatter+表格的 markdown 看板")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    board = env["tmp"] / "board.md"
    run_cmd(env["hub"], "status", "--board", str(board))
    t = board.read_text(encoding="utf-8")
    return "type: skillhub-board" in t and "# skillhub 全局状态看板" in t and env["project"].name in t


@check("v0.2", "forget 把项目从台账移除")
def _(env):
    run_cmd(env["hub"], "apply", "--profile", "writing", "--project", str(env["project"]))
    code, out = run_cmd(env["hub"], "forget", "--project", str(env["project"]))
    return code == 0 and "已从台账移除" in out and load_state(env["hub"])["projects"] == {}


@check("v0.2", "forget 未登记项目:友好提示不报错")
def _(env):
    code, out = run_cmd(env["hub"], "forget", "--project", str(env["project"]))
    return code == 0 and "没有这个项目" in out


def display_width(text: str) -> int:
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def main_run() -> int:
    print("=" * 60)
    print("skillhub 验收测试 — 逐条对照开发要求")
    print("=" * 60)
    passed = 0
    last_ver = None
    for version, desc, fn in CHECKS:
        if version != last_ver:
            print(f"\n[{version}]")
            last_ver = version
        try:
            with tempfile.TemporaryDirectory() as d:
                ok = bool(fn(build_env(Path(d))))
            err = ""
        except Exception as exc:  # noqa: BLE001
            ok = False
            err = f"  <- 异常: {exc!r}"
        dots = "." * max(3, 56 - display_width(desc))
        print(f"  {desc} {dots} {'PASS' if ok else 'FAIL'}{err}")
        if ok:
            passed += 1
    total = len(CHECKS)
    print("\n" + "=" * 60)
    mark = "全部通过 OK" if passed == total else "有失败项"
    print(f"结果: {passed}/{total} 通过  {mark}")
    print("=" * 60)
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main_run())
