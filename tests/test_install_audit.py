from pathlib import Path

from skillhub.install_audit import audit_install


def test_install_audit_reports_broken_direct_and_profile_drift(tmp_path: Path):
    root = tmp_path / "hub"
    source = tmp_path / "source"
    project = tmp_path / "project"
    source.mkdir(); project.mkdir(); (root / "profiles").mkdir(parents=True); (root / "adapters").mkdir()
    (source / "SKILL.md").write_text("---\ndescription: demo\n---\n", encoding="utf-8")
    (root / "registry.yaml").write_text(f"skills:\n  demo:\n    display_name: demo\n    source: {source}\n", encoding="utf-8")
    (root / "profiles" / "dev.yaml").write_text("name: dev\nadapters: [codex]\nenable: [demo]\n", encoding="utf-8")
    (root / "adapters" / "codex.yaml").write_text("name: codex\nentrypoint: .agents/skills\n", encoding="utf-8")
    entry = project / ".agents/skills"; entry.mkdir(parents=True)
    (entry / "demo").symlink_to(tmp_path / "missing")
    (entry / "manual").mkdir(); (entry / "manual/SKILL.md").write_text("# manual\n", encoding="utf-8")
    result = audit_install(root, project, profile_name="dev")
    ids = {issue.rule_id for issue in result.issues}
    assert {"INSTALL001", "INSTALL002", "INSTALL004"} <= ids
    assert result.exit_code() == 1
