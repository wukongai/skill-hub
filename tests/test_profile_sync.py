import json

import pytest
from skillhub.cli import main
from skillhub.config import load_state, record_apply
from skillhub.install_planner import (
    apply_install_plan,
    create_install_plan,
    undo_change_record,
    verify_change_record,
)


@pytest.fixture
def hub(tmp_path):
    for name in ("profiles", "adapters", "source", "project"):
        (tmp_path / name).mkdir()
    for a in ("alpha", "beta"):
        (tmp_path / "adapters" / (a + ".yaml")).write_text(f"entrypoint: .{a}/skills")
    (tmp_path / "source/SKILL.md").write_text("v1")
    (tmp_path / "registry.yaml").write_text(
        f"skills:\n  demo:\n    source: {tmp_path / 'source'}"
    )
    (tmp_path / "profiles/work.yaml").write_text(
        "adapters: [alpha, beta]\nenable: [demo]"
    )
    return tmp_path


def plan(hub):
    return create_install_plan(
        hub, hub / "source", hub / "project", scope="profile", profile_name="work"
    )


def test_sync_recovery_and_live_updates(hub):
    link = hub / "project/.alpha/skills/demo"
    link.parent.mkdir(parents=True)
    link.symlink_to(hub / "source")
    change = apply_install_plan(hub, plan(hub).id, approved=True)
    assert len(change.created) == len(change.unchanged) == 1
    (hub / "source/SKILL.md").write_text("v2")
    assert (hub / "project/.beta/skills/demo/SKILL.md").read_text() == "v2"
    assert verify_change_record(hub, change.id).undo_available
    undo_change_record(hub, change.id)
    assert link.exists() and not (hub / "project/.beta/skills/demo").is_symlink()
    assert not load_state(hub)["projects"]


def test_original_assignment_restored(hub):
    record_apply(hub, hub / "project", "work", "previous")
    original = load_state(hub)
    change = apply_install_plan(hub, plan(hub).id, approved=True)
    undo_change_record(hub, change.id)
    assert load_state(hub) == original


def test_no_rollback_after_new_assignment(hub):
    change = apply_install_plan(hub, plan(hub).id, approved=True)
    record_apply(hub, hub / "project", "other", "later")
    assert not verify_change_record(hub, change.id).undo_available
    with pytest.raises(SystemExit):
        undo_change_record(hub, change.id)
    assert (hub / "project/.alpha/skills/demo").is_symlink()


def test_stale_profile(hub):
    p = plan(hub)
    (hub / "profiles/work.yaml").write_text("adapters: [alpha]\nenable: [demo]")
    with pytest.raises(SystemExit):
        apply_install_plan(hub, p.id, approved=True)
    assert not list((hub / "project").iterdir())


def test_sync_cli(hub, capsys):
    assert (
        main(
            [
                "--root",
                str(hub),
                "sync-plan",
                "--project",
                str(hub / "project"),
                "--profile",
                "work",
                "--json",
            ]
        )
        == 0
    )
    data = json.loads(capsys.readouterr().out)
    assert len(data["actions"]) == 2
    assert not list((hub / "project").iterdir())
