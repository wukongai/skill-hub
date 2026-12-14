from __future__ import annotations

from pathlib import Path

from skillhub.inventory import build_inventory


def test_inventory_classifies_global_profile_direct_and_broken(tmp_path: Path):
    root = tmp_path / "hub"
    home = tmp_path / "home"
    project = tmp_path / "project"
    source = tmp_path / "source" / "demo"
    direct = tmp_path / "direct"
    (root / "profiles").mkdir(parents=True)
    (root / "adapters").mkdir()
    source.mkdir(parents=True)
    direct.mkdir()
    project.mkdir()
    (source / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
    (direct / "SKILL.md").write_text("# Direct\n", encoding="utf-8")
    (root / "registry.yaml").write_text(
        f"skills:\n  demo:\n    display_name: demo\n    source: {source}\n",
        encoding="utf-8",
    )
    (root / "profiles" / "dev.yaml").write_text(
        "name: dev\nadapters: [codex]\nenable: [demo]\n", encoding="utf-8"
    )
    (root / "adapters" / "codex.yaml").write_text(
        "name: codex\nentrypoint: .agents/skills\n", encoding="utf-8"
    )
    global_dir = home / ".agents" / "skills"
    project_dir = project / ".agents" / "skills"
    global_dir.mkdir(parents=True)
    project_dir.mkdir(parents=True)
    (global_dir / "demo").symlink_to(source)
    (project_dir / "direct").symlink_to(direct)
    (project_dir / "broken").symlink_to(tmp_path / "missing")

    report = build_inventory(root, project, home=home)
    by_name = {item["name"]: item for item in report["exposures"]}
    assert by_name["demo"]["classification"] == "profile-managed"
    assert by_name["direct"]["classification"] == "direct"
    assert by_name["broken"]["classification"] == "broken"
    assert report["summary"] == {"global": 1, "project": 2, "direct": 1, "broken": 1}
