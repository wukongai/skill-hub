"""工作台 MVP 后端测试:build_state / do_apply 纯逻辑 + http 集成(GET state / POST apply)。

全部在 tmp_path 临时 hub 中进行,不触碰真实项目;集成测试用 127.0.0.1:0 自动选空闲端口。
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from skillhub.cli import main
from skillhub.serve import (
    apply_profile_plan,
    build_state,
    create_profile_plan,
    do_apply,
    make_handler,
    undo_record,
)

SKILLS = {"skill-a": "技能甲", "skill-b": "技能乙"}


@pytest.fixture()
def env(tmp_path: Path) -> dict[str, Path]:
    """搭一个迷你 hub + 假 skill source + 一个假项目(与 test_cli 同构,精简版)。"""
    hub = tmp_path / "hub"
    (hub / "profiles").mkdir(parents=True)
    (hub / "adapters").mkdir()
    sources = tmp_path / "sources"

    registry_lines = ["skills:"]
    for key, name in SKILLS.items():
        skill_dir = sources / name
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            f"---\nname: {key}\ndescription: 用于测试明确项目中的固定能力。\n---\n\n# {name}\n",
            encoding="utf-8",
        )
        registry_lines += [
            f"  {key}:",
            f"    display_name: {name}",
            f"    source: {skill_dir}",
        ]
    (hub / "registry.yaml").write_text("\n".join(registry_lines) + "\n", encoding="utf-8")

    (hub / "adapters" / "claude-code.yaml").write_text(
        "name: claude-code\nentrypoint: .claude/skills\n", encoding="utf-8"
    )
    (hub / "profiles" / "writing.yaml").write_text(
        "name: writing\nadapters: [claude-code]\nenable:\n  - skill-a\n  - skill-b\n",
        encoding="utf-8",
    )

    project = tmp_path / "project"
    project.mkdir()
    return {"hub": hub, "sources": sources, "project": project, "tmp": tmp_path}


def run(env: dict[str, Path], *argv: str) -> int:
    return main(["--root", str(env["hub"]), *argv])


def apply_once(env: dict[str, Path]) -> str:
    """用 CLI 真 apply 一次造台账,返回台账里该项目的 key(resolve 后的绝对路径)。"""
    run(env, "apply", "--profile", "writing", "--project", str(env["project"]))
    return str(env["project"].resolve())


# ---------------------------------------------------------------------------
# build_state
# ---------------------------------------------------------------------------


def test_build_state_empty_ledger(env):
    """台账为空时 projects 为空,但 profiles 仍可列出(空态友好)。"""
    state = build_state(env["hub"])
    assert state["projects"] == []
    assert [p["name"] for p in state["profiles"]] == ["writing"]


def test_build_state_healthy_project(env):
    """验收 2:apply 后项目出现在 state,skill 并集正确,健康徽章 ok。"""
    key = apply_once(env)
    state = build_state(env["hub"])
    assert len(state["projects"]) == 1
    proj = state["projects"][0]
    assert proj["path"] == key
    assert proj["profiles"] == ["writing"]
    assert {s["display_name"] for s in proj["skills"]} == {"技能甲", "技能乙"}
    assert proj["health"] == {"broken": 0, "foreign": 0}
    assert proj["drift"] == {"missing": 0, "extra": 0}
    assert proj["has_problem"] is False


def test_build_state_broken_source(env):
    """删 source 后,build_state 报 broken 且 has_problem=True(徽章驱动)。"""
    apply_once(env)
    source = env["sources"] / "技能乙"
    (source / "SKILL.md").unlink()
    source.rmdir()
    proj = build_state(env["hub"])["projects"][0]
    assert proj["health"]["broken"] >= 1
    assert proj["has_problem"] is True


# ---------------------------------------------------------------------------
# do_apply(写操作 + 安全校验)
# ---------------------------------------------------------------------------


def test_do_apply_success(env):
    """验收 3 基础:对台账已知项目 do_apply 成功返回 200/ok。"""
    key = apply_once(env)
    # 制造一处 missing:删掉一个已部署的 symlink,再 do_apply 应修复(changed>=1)
    (env["project"] / ".claude" / "skills" / "技能甲").unlink()
    status, body = do_apply(env["hub"], key, "writing")
    assert status == 200
    assert body["ok"] is True
    assert body["changed"] >= 1


def test_do_apply_rejects_unknown_project(env):
    """安全 D-W2:不在台账的项目路径 → 400 拒绝,不写文件。"""
    status, body = do_apply(env["hub"], str(env["tmp"] / "stranger"), "writing")
    assert status == 400
    assert body["ok"] is False
    assert "台账" in body["error"]


def test_do_apply_rejects_unknown_profile(env):
    """校验:profile 不存在 → 400。"""
    key = apply_once(env)
    status, body = do_apply(env["hub"], key, "no-such-profile")
    assert status == 400
    assert body["ok"] is False


def test_profile_plan_apply_and_undo_only_owned_link(env):
    key = apply_once(env)
    missing = env["project"] / ".claude" / "skills" / "技能甲"
    existing = env["project"] / ".claude" / "skills" / "技能乙"
    missing.unlink()

    status, body = create_profile_plan(env["hub"], key, "writing")
    assert status == 200
    actions = {item["destination"]: item["action"] for item in body["plan"]["actions"]}
    assert actions[str(missing)] == "create"
    assert actions[str(existing)] == "keep"

    status, applied = apply_profile_plan(env["hub"], body["plan"]["id"])
    assert status == 200
    assert applied["message"] == "安装完成并验证"
    assert missing.is_symlink() and existing.is_symlink()

    status, undone = undo_record(env["hub"], applied["record"]["id"])
    assert status == 200
    assert undone["record"]["status"] == "rolled_back"
    assert not missing.exists()
    assert existing.is_symlink()


def test_profile_plan_rejects_target_drift(env):
    key = apply_once(env)
    target = env["project"] / ".claude" / "skills" / "技能甲"
    target.unlink()
    status, body = create_profile_plan(env["hub"], key, "writing")
    assert status == 200
    target.mkdir()

    status, applied = apply_profile_plan(env["hub"], body["plan"]["id"])
    assert status == 400
    assert "已过期" in applied["error"]


# ---------------------------------------------------------------------------
# http 集成:真起 ThreadingHTTPServer,走 urllib
# ---------------------------------------------------------------------------


@pytest.fixture()
def server(env):
    """在 127.0.0.1:0(系统选空闲端口)起服务,yield base_url,测完优雅关停。"""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(env["hub"]))
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2)


# 显式绕过系统代理:本机有 Clash Verge fake-ip 代理会拦 127.0.0.1 请求导致超时
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _get_json(url: str) -> dict:
    with _OPENER.open(url, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post_json(url: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with _OPENER.open(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_http_get_index(env, server):
    """GET / 返回前端 html。"""
    with _OPENER.open(server + "/", timeout=5) as resp:
        assert resp.status == 200
        body = resp.read().decode("utf-8")
    assert "skillhub 工作台" in body


def test_http_get_state(env, server):
    """GET /api/state 返回结构化台账 JSON。"""
    apply_once(env)
    data = _get_json(server + "/api/state")
    assert len(data["projects"]) == 1
    assert data["projects"][0]["profiles"] == ["writing"]


def test_http_post_apply_and_refresh(env, server):
    """验收 3 端到端:POST /api/apply 成功后,再 GET /api/state 漂移归零。"""
    key = apply_once(env)
    # 删一个链接造 missing
    (env["project"] / ".claude" / "skills" / "技能甲").unlink()
    before = _get_json(server + "/api/state")["projects"][0]
    assert before["drift"]["missing"] >= 1

    status, body = _post_json(server + "/api/apply", {"project": key, "profile": "writing"})
    assert status == 200 and body["ok"] is True

    after = _get_json(server + "/api/state")["projects"][0]
    assert after["drift"]["missing"] == 0  # 实时刷新后漂移修复


def test_http_post_apply_bad_project(env, server):
    """验收 4:不合法 project → 400 JSON 错误,服务不崩(仍能继续 GET)。"""
    status, body = _post_json(
        server + "/api/apply", {"project": "/nope", "profile": "writing"}
    )
    assert status == 400 and body["ok"] is False
    # 服务仍存活
    assert "projects" in _get_json(server + "/api/state")


def test_http_plan_apply_records_and_undo(env, server):
    key = apply_once(env)
    missing = env["project"] / ".claude" / "skills" / "技能甲"
    missing.unlink()

    status, planned = _post_json(
        server + "/api/install-plan", {"project": key, "profile": "writing"}
    )
    assert status == 200 and planned["ok"] is True

    status, applied = _post_json(
        server + "/api/apply-plan", {"plan_id": planned["plan"]["id"]}
    )
    assert status == 200 and applied["record"]["status"] == "verified"
    records = _get_json(server + "/api/records")["records"]
    assert any(item["id"] == applied["record"]["id"] for item in records)

    status, undone = _post_json(
        server + "/api/undo", {"record_id": applied["record"]["id"]}
    )
    assert status == 200 and undone["record"]["status"] == "rolled_back"
