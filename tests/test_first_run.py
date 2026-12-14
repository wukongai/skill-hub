import json
from pathlib import Path

import pytest
from skillhub.cli import main
from skillhub.inspector import demo_report


def test_lesson():
    data = demo_report()
    assert data["mode"] == "demo"
    assert [len(data[k]) for k in ("assets", "entries", "plugins")] == [6, 9, 2]
    matches = [x for x in data["entries"] if x["name"] == "Writing Helper"]
    assert len(matches) == 2 and len({x["source"] for x in matches}) == 1
    assert any(
        i["name"] == "Research Notes" and i["kind"] == "断链" for i in data["issues"]
    )


@pytest.fixture
def blank(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("SKILLHUB_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_portable_init(blank):
    assert main(["init"]) == 0
    root = blank / ".skillhub"
    reg = root / "registry.yaml"
    assert reg.is_file() and (root / "adapters/codex.yaml").is_file()
    reg.write_text("skills: {}  # keep\n", encoding="utf-8")
    assert main(["init"]) == 0
    assert "keep" in reg.read_text()
    assert main(["list"]) == 0


def test_new_user_no_writes(blank, capsys):
    project = blank / "sandbox"
    skill = project / ".agents/skills/one"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# sample")
    assert main(["inspect", "--project", str(project), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["entries"][0]["name"] == "one"
    assert not (blank / ".skillhub").exists()
    assert main(["open", "--demo", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "demo"
    assert main(["list"]) == 0
    assert not (blank / ".skillhub").exists()


def test_explicit_root_wins(blank, monkeypatch):
    other = blank / "other"
    monkeypatch.setenv("SKILLHUB_HOME", str(other))
    assert main(["--root", str(blank / "custom"), "init"]) == 0
    assert not other.exists()
    assert main(["init"]) == 0
    assert (other / "registry.yaml").is_file()
    assert not (blank / ".skillhub").exists()
