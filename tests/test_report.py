from __future__ import annotations

import json
from pathlib import Path

from skillhub.report import build_report, format_report_text


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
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
    return root, home, project


def test_report_preserves_identity_evidence_and_coverage(tmp_path: Path):
    root, home, project = _fixture(tmp_path)
    report = build_report(
        root,
        project,
        home=home,
        report_id="report-test",
        generated_at="2026-10-30T00:00:00+00:00",
    )

    assert report["schema_version"] == "1"
    assert report["report_id"] == "report-test"
    assert report["coverage"]["status"] == "partial"
    assert report["coverage"]["roots"] == {
        "global": str(home.resolve()),
        "project": str(project.resolve()),
    }
    assert report["assets"] == [
        {
            "id": "demo",
            "display_name": "demo",
            "source": str((tmp_path / "source" / "demo").resolve()),
            "source_exists": True,
            "profiles": ["dev"],
        }
    ]
    by_name = {item["name"]: item for item in report["exposures"]}
    assert by_name["demo"]["classification"] == "profile-managed"
    assert by_name["demo"]["evidence"][0]["status"] == "observed"
    assert by_name["broken"]["target"] is None
    assert by_name["broken"]["evidence"][0]["status"] == "broken"
    assert report["summary"]["registered_assets"] == 1
    assert report["summary"]["exposures"] == 3
    assert report["summary"]["broken"] == 1
    assert any(issue["type"] == "broken" for issue in report["issues"])


def test_report_is_read_only_and_text_is_human_readable(tmp_path: Path):
    root, home, project = _fixture(tmp_path)
    before = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))
    report = build_report(root, project, home=home, report_id="report-readonly")
    after = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))

    assert before == after
    json.dumps(report, ensure_ascii=False)
    output = format_report_text(report)
    assert "报告:report-readonly" in output
    assert "覆盖:partial" in output
    assert "断链入口:1" in output
