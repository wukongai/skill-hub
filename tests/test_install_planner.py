from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from skillhub.install_planner import (
    apply_install_plan,
    create_install_plan,
    recommend_install_scope,
    undo_change_record,
    verify_change_record,
)
from skillhub.state import load_verification_record
from skillhub.state import load_install_plan


@pytest.fixture()
def env(tmp_path: Path):
    root = tmp_path / "hub"
    source = tmp_path / "source" / "demo-skill"
    project = tmp_path / "project"
    source.mkdir(parents=True)
    project.mkdir()
    (source / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: 用于重复执行一个清楚的工程任务。\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    (root / "profiles").mkdir(parents=True)
    (root / "adapters").mkdir()
    (root / "registry.yaml").write_text(
        f"skills:\n  demo:\n    display_name: demo-skill\n    source: {source}\n",
        encoding="utf-8",
    )
    (root / "adapters" / "codex.yaml").write_text(
        "name: codex\nentrypoint: .agents/skills\n", encoding="utf-8"
    )
    (root / "adapters" / "claude-code.yaml").write_text(
        "name: claude-code\nentrypoint: .claude/skills\n", encoding="utf-8"
    )
    (root / "profiles" / "development.yaml").write_text(
        "name: development\nadapters: [codex, claude-code]\nenable: [demo]\n",
        encoding="utf-8",
    )
    return {"root": root, "source": source, "project": project}


def test_recommends_existing_profile(env):
    result = recommend_install_scope(env["root"], env["source"], env["project"])
    assert result.recommended_scope == "profile"
    assert result.recommended_profile == "development"
    assert result.security_gate == "pass"


def test_recommends_project_for_unregistered_low_evidence_skill(env, tmp_path):
    source = tmp_path / "local-skill"
    source.mkdir()
    (source / "SKILL.md").write_text(
        "---\nname: local-skill\ndescription: 用于明确项目中的轻量任务。\n---\n",
        encoding="utf-8",
    )
    result = recommend_install_scope(env["root"], source, env["project"])
    assert result.recommended_scope == "project"


def test_recommends_plugin_for_runtime_dependency(env):
    result = recommend_install_scope(
        env["root"], env["source"], env["project"], runtime_required=True
    )
    assert result.recommended_scope == "plugin"


def test_recommends_profile_without_single_skill_quality_gate(env):
    (env["source"] / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: 自动 write 外部状态。\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    result = recommend_install_scope(env["root"], env["source"], env["project"])
    assert result.recommended_scope == "profile"
    assert result.security_gate == "pass"


def test_recommends_archive_for_retired_skill(env):
    (env["source"] / "skill.contract.yaml").write_text(
        "name: demo-skill\nkind: atomic\nstatus: retired\ninputs: []\noutputs: []\nstops: []\nforbidden: []\n",
        encoding="utf-8",
    )
    result = recommend_install_scope(env["root"], env["source"], env["project"])
    assert result.recommended_scope == "archive"


def test_recommends_global_after_three_registered_projects(env):
    projects = {}
    for index in range(3):
        project = env["root"].parent / f"project-{index}"
        project.mkdir()
        projects[str(project.resolve())] = {"profiles": ["development"]}
    (env["root"] / "state.yaml").write_text(
        yaml.safe_dump({"projects": projects}, allow_unicode=True),
        encoding="utf-8",
    )
    result = recommend_install_scope(env["root"], env["source"], env["project"])
    assert result.recommended_scope == "global"


def test_project_plan_preview_writes_nothing(env):
    plan = create_install_plan(env["root"], env["source"], env["project"], scope="project")
    assert len(plan.actions) == 2
    assert all(action.action == "create" for action in plan.actions)
    assert all(action.before == "missing" and action.after.startswith("symlink:") for action in plan.actions)
    assert not (env["project"] / ".agents/skills/demo-skill").exists()


def test_apply_requires_approval(env):
    plan = create_install_plan(env["root"], env["source"], env["project"], scope="project")
    with pytest.raises(SystemExit, match="批准"):
        apply_install_plan(env["root"], plan.id, approved=False)


def test_apply_verify_and_undo(env):
    plan = create_install_plan(env["root"], env["source"], env["project"], scope="project")
    record = apply_install_plan(env["root"], plan.id, approved=True)

    assert record.status == "verified"
    assert len(record.created) == 2
    persisted_plan = load_install_plan(env["root"], plan.id)
    assert persisted_plan.approval["status"] == "approved"
    assert persisted_plan.approval["source"] == "explicit_cli_apply"
    automatic = load_verification_record(env["root"], record.verification["record_id"])
    assert automatic.status == "verified"
    verification = verify_change_record(env["root"], record.id)
    assert verification.status == "verified"
    assert verification.undo_available is True

    undone = undo_change_record(env["root"], record.id)
    assert undone.status == "rolled_back"
    assert not (env["project"] / ".agents/skills/demo-skill").exists()


def test_stale_plan_is_rejected(env):
    plan = create_install_plan(env["root"], env["source"], env["project"], scope="project")
    (env["source"] / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: changed\n---\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="过期"):
        apply_install_plan(env["root"], plan.id, approved=True)


def test_global_requires_extra_approval(env):
    plan = create_install_plan(env["root"], env["source"], env["project"], scope="global")
    with pytest.raises(SystemExit, match="Global"):
        apply_install_plan(env["root"], plan.id, approved=True, global_approved=False)


def test_real_file_conflict_is_never_overwritten(env):
    conflict = env["project"] / ".agents/skills/demo-skill"
    conflict.parent.mkdir(parents=True)
    conflict.write_text("mine", encoding="utf-8")
    plan = create_install_plan(env["root"], env["source"], env["project"], scope="project")
    assert plan.conflicts == [str(conflict)]
    with pytest.raises(SystemExit, match="冲突"):
        apply_install_plan(env["root"], plan.id, approved=True)
    assert conflict.read_text(encoding="utf-8") == "mine"
