"""中心台账 + status + 看板 行为测试(v0.2)。

对应 v0.2.0 spec 验收。自带精简 env fixture,不依赖 test_cli。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from skillhub.cli import main
from skillhub.config import load_state

SKILLS = {"skill-a": "技能甲", "skill-b": "技能乙"}


@pytest.fixture()
def env(tmp_path: Path) -> dict[str, Path]:
    hub = tmp_path / "hub"
    (hub / "profiles").mkdir(parents=True)
    (hub / "adapters").mkdir()
    sources = tmp_path / "sources"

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
    (tmp_path / "project").mkdir()
    return {"hub": hub, "sources": sources, "project": tmp_path / "project", "tmp": tmp_path}


def run(env: dict[str, Path], *argv: str) -> int:
    return main(["--root", str(env["hub"]), *argv])


# ---------------------------------------------------------------------------
# apply 台账集成
# ---------------------------------------------------------------------------


def test_apply_records_state(env):
    """apply 成功后,项目 + profile 进台账。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    state = load_state(env["hub"])
    key = str(env["project"].resolve())
    assert key in state["projects"]
    assert state["projects"][key]["profiles"] == ["writing"]
    assert state["projects"][key]["last_apply"] is not None


def test_apply_dry_run_no_state(env):
    """--dry-run 不写台账。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]), "--dry-run")
    assert load_state(env["hub"])["projects"] == {}


def test_apply_no_track_no_state(env):
    """--no-track 执行但不记台账。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]), "--no-track")
    assert load_state(env["hub"])["projects"] == {}
    assert (env["project"] / ".claude/skills/技能甲").is_symlink()


def test_apply_profile_dedup(env):
    """同一项目重复 apply 同 profile,台账不重复。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    key = str(env["project"].resolve())
    assert load_state(env["hub"])["projects"][key]["profiles"] == ["writing"]


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------


def test_status_empty(env, capsys):
    """空台账 status:退出码 0 + 提示。"""
    code = run(env, "status")
    out = capsys.readouterr().out
    assert code == 0
    assert "台账为空" in out


def test_status_healthy(env, capsys):
    """健康项目 status:退出码 0,矩阵含项目名 + profile。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    capsys.readouterr()
    code = run(env, "status")
    out = capsys.readouterr().out
    assert code == 0
    assert env["project"].name in out
    assert "writing" in out


def test_status_reports_broken(env, capsys):
    """删 source 后 status 健康列报 broken + 退出码 1。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    src = env["sources"] / "技能甲"
    (src / "SKILL.md").unlink()
    src.rmdir()
    capsys.readouterr()
    code = run(env, "status")
    out = capsys.readouterr().out
    assert code == 1
    assert "broken" in out


def test_status_reports_missing(env, capsys):
    """删一个 link 后 status 漂移列报 missing + 退出码 1。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    (env["project"] / ".claude/skills/技能甲").unlink()
    capsys.readouterr()
    code = run(env, "status")
    out = capsys.readouterr().out
    assert code == 1
    assert "missing" in out


def test_status_board_generated(env):
    """--board 生成带 frontmatter + 表格的 markdown 看板。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    board = env["tmp"] / "看板.md"
    run(env, "status", "--board", str(board))
    text = board.read_text(encoding="utf-8")
    assert "type: skillhub-board" in text
    assert "# skillhub 全局状态看板" in text
    assert "| 项目 |" in text
    assert env["project"].name in text


# ---------------------------------------------------------------------------
# forget
# ---------------------------------------------------------------------------


def test_forget_removes_from_state(env, capsys):
    """forget 后项目从台账消失,status 回到空。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    code = run(env, "forget", "--project", str(env["project"]))
    out = capsys.readouterr().out
    assert code == 0
    assert "已从台账移除" in out
    assert load_state(env["hub"])["projects"] == {}


def test_forget_unknown_project(env, capsys):
    """forget 不在台账里的项目:友好提示,不报错。"""
    code = run(env, "forget", "--project", str(env["project"]))
    out = capsys.readouterr().out
    assert code == 0
    assert "没有这个项目" in out
