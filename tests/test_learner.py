"""Learner release acceptance. Real files under a disposable home only."""

import io
import json
import os
import threading
import zipfile
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from skillhub import cli, serve
from skillhub.bootstrap import initialize
from skillhub.config import load_registry, load_state, record_apply


def observe(key, **fields):
    if target := os.getenv("SKILLHUB_TEST_RESULTS"):
        (Path(target) / (key + ".json")).write_text(json.dumps(fields))


@pytest.fixture
def lab(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SKILLHUB_HOME", raising=False)
    hub = home / ".skillhub"
    initialize(hub)
    for folder in ("notes", "checks", "other"):
        src = home / folder
        src.mkdir()
        (src / "SKILL.md").write_text(
            f"---\nname: {folder}\ndescription: practice\n---\n# {folder}"
        )
    project = home / "示例 project"
    project.mkdir()
    return hub, project


def test_drift_union(lab, capsys):
    root, project = lab
    items = {n: {"source": str(root.parent / n)} for n in ["notes", "checks", "other"]}
    (root / "registry.yaml").write_text(yaml.safe_dump({"skills": items}))
    for name, adapters, skills in [
        ("starter", ["codex"], ["notes"]),
        ("writing", ["codex", "claude-code"], ["notes", "checks"]),
    ]:
        (root / "profiles" / (name + ".yaml")).write_text(
            yaml.safe_dump(dict(name=name, adapters=adapters, enable=skills))
        )
        record_apply(root, project, name, "test")
    for adapter in [".agents", ".claude"]:
        dst = project / adapter / "skills"
        dst.mkdir(parents=True)
        for n in ("notes", "checks"):
            (dst / n).symlink_to(root.parent / n)

    def drift():
        return serve.build_state(root)["projects"][0]["drift"]

    clean = drift()
    assert clean == {"missing": 0, "extra": 0}
    assert cli.status(root) == 0 and "extra" not in capsys.readouterr().out
    (dst / "other").symlink_to(root.parent / "other")
    (project / ".agents/skills/notes").unlink()
    result = drift()
    assert result == {"missing": 1, "extra": 1}
    assert cli.status(root) == 1 and "1 missing, 1 extra" in capsys.readouterr().out
    observe(
        "DRIFT",
        full_extra=clean["extra"],
        shared_missing=result["missing"],
        real_extra=result["extra"],
    )


def test_local_sources(lab):
    from skillhub import library

    root, project = lab
    src = root.parent / "notes"
    original = (root / "registry.yaml").read_bytes()
    entry = library.register(root, src)
    assert "notes" in load_registry(root)
    assert entry["key"] == "notes" and load_registry(root)["notes"].source == src
    assert any(f.read_bytes() == original for f in (root / "backups").iterdir())
    with pytest.raises(ValueError, match="已"):
        library.register(root, src)
    with pytest.raises(ValueError):
        library.register(root, project)
    with pytest.raises(ValueError):
        library.register(root, root.parent / "checks", key="../oops")
    assert not (root.parent / "oops").exists()
    assert len(load_registry(root)) == 1
    observe(
        "LOCAL",
        registered=len(load_registry(root)),
        duplicate_blocked=load_registry(root)["notes"].source == src,
        invalid_blocked=not any(project.iterdir()),
    )


def archive(entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for key, value in entries.items():
            z.writestr(key, value)
    return stream.getvalue()


def test_github_snapshot(lab, monkeypatch):
    from skillhub import github

    root, _ = lab
    raw = archive(
        {
            "kit-main/skills/notes/SKILL.md": "# notes",
            "kit-main/skills/notes/docs/read.md": "ok",
            "kit-main/skills/extra/SKILL.md": "# extra",
        }
    )
    monkeypatch.setattr(github, "download", lambda repo: raw)
    preview = github.preview("https://github.com/sample/kit")
    assert sorted(preview["skills"]) == ["skills/extra", "skills/notes"]
    assert preview["repo"] == "sample/kit"
    with pytest.raises(ValueError):
        github.import_skill(root, "sample/kit", "skills/notes", "stale")
    selected = github.import_skill(
        root, preview["repo"], "skills/notes", preview["digest"]
    )
    path = Path(selected["source"])
    assert (path / "docs/read.md").read_text() == "ok" and not (
        path.parent / "extra"
    ).exists()
    assert load_registry(root)["notes"].source == path
    for bad in [
        "https://other.invalid/sample/kit",
        "../evil",
        "sample/kit?token=secret",
        "http://github.com/sample/kit",
    ]:
        with pytest.raises(ValueError):
            github.preview(bad)
    malicious = archive(
        {"kit-main/notes/SKILL.md": "data", "kit-main/notes/../../outside": "bad"}
    )
    monkeypatch.setattr(github, "download", lambda repo: malicious)
    with pytest.raises(ValueError):
        github.preview("sample/kit")
    assert not (root / "outside").exists()
    observe(
        "GITHUB",
        found=len(preview["skills"]),
        selected=selected["key"],
        outside=(root / "outside").exists(),
        unsafe_rejected=len(load_registry(root)) == 1,
    )


@contextmanager
def client(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(
            target=server.serve_forever, args=(0.015,), daemon=True
        )
        thread.start()

        def call(route, body=None, *, origin=None, code=200):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            headers = {"Content-Type": "application/json", "X-Skill-Hub": "studio"}
            if origin:
                headers["Origin"] = origin
            conn.request(
                "GET" if body is None else "POST",
                route,
                None if body is None else json.dumps(body),
                headers,
            )
            resp = conn.getresponse()
            data = resp.read()
            conn.close()
            call.last_status = resp.status
            call.location = resp.getheader("Location")
            assert resp.status == code, (resp.status, data[:180])
            if resp.getheader("Content-Type", "").startswith("application/json"):
                return json.loads(data)
            return data.decode()

        try:
            yield call
        finally:
            server.shutdown()
            thread.join(2)


def configure(call, root, project):
    call("/api/local", {"source": str(root.parent / "notes")})
    call(
        "/api/profile",
        {"name": "写作", "skills": ["notes"], "agents": ["codex", "claude-code"]},
    )
    call("/api/project", {"project": str(project)})
    return {"project": str(project), "profile": "写作"}


def test_assign_preview_and_confirm(lab):
    from skillhub.studio import handler

    root, project = lab
    with client(handler(root, project)) as call:
        args = configure(call, root, project)
        foreign = call(
            "/api/project",
            {"project": str(project)},
            origin="https://example.invalid",
            code=403,
        )
        foreign_status = call.last_status
        assert not foreign.get("ok")
        call("/api/project", {"project": str(Path.home())}, code=400)
        call(
            "/api/profile",
            {"name": "../x", "skills": ["notes"], "agents": ["codex"]},
            code=400,
        )
        plan = call("/api/install-plan", args)["plan"]
        before = list(project.iterdir())
        assert not before and len(plan["actions"]) == 2
        result = call("/api/apply-plan", {"plan_id": plan["id"]})["record"]
        assert result["status"] == "verified" and len(result["created"]) == 2
        assert all(
            Path(c["path"]).resolve() == root.parent / "notes"
            for c in result["created"]
        )
        state = call("/api/state")
        assert state["projects"][0]["profiles"] == ["写作"]
        view = call("/api/project-scan", {"project": str(project)})
        assert sorted(item["agent"] for item in view["entries"]) == [
            "claude-code",
            "codex",
        ]
        call("/api/project-scan", {"project": str(root.parent / "other")}, code=400)
        other = root.parent / "collision"
        occupied = other / ".agents/skills/notes"
        occupied.mkdir(parents=True)
        call("/api/project", {"project": str(other)})
        conflict = call("/api/install-plan", dict(args, project=str(other)))["plan"]
        assert conflict["conflicts"]
        call("/api/apply-plan", {"plan_id": conflict["id"]}, code=400)
        assert not (other / ".claude").exists() and not occupied.is_symlink()
        observe(
            "ASSIGN",
            before=len(before),
            created=len(result["created"]),
            foreign_request=foreign_status,
            collision_blocked=not (other / ".claude").exists(),
        )


def test_restore_after_restart(lab):
    from skillhub.studio import handler

    root, project = lab
    kept = project / ".agents/skills/notes"
    kept.parent.mkdir(parents=True)
    kept.symlink_to(root.parent / "notes")

    def execute(call, args):
        plan = call("/api/install-plan", args)["plan"]
        return call("/api/apply-plan", {"plan_id": plan["id"]})["record"]

    with client(handler(root, project)) as call:
        args = configure(call, root, project)
        record = execute(call, args)
        assert len(record["created"]) == len(record["unchanged"]) == 1
    with client(handler(root, project)) as call:
        data = call("/api/state")
        assert [r["id"] for r in data.get("records", [])] == [record["id"]]
        ident = {"record_id": record["id"]}
        assert call("/api/verify", ident)["verification"]["undo_available"]
        call("/api/undo", ident)
        after = call("/api/state")
        assert (
            not after["projects"][0]["profiles"]
            and after["records"][0]["rolled_back_at"]
        )
        remaining = list(project.glob("*/skills/notes"))
        assert remaining == [kept] and kept.is_symlink()
        r2 = execute(call, args)
        link = Path(r2["created"][0]["path"])
        link.unlink()
        link.mkdir()
        (link / "mine").write_text("retained")
        bad = {"record_id": r2["id"]}
        assert call("/api/verify", bad)["verification"]["status"] == "drifted"
        call("/api/undo", bad, code=400)
        assert (link / "mine").read_text() == "retained" and kept.is_symlink()
        observe(
            "RESTORE",
            created=len(record["created"]),
            kept=len(record["unchanged"]),
            remaining=len(remaining),
            drift_blocked=(link / "mine").exists(),
        )


def test_guide_practice_boundary(lab, monkeypatch):
    from skillhub import studio, inspector_http

    root, project = lab
    assert (
        "--practice"
        in cli.build_parser()
        ._subparsers._group_actions[0]
        .choices["serve"]
        .format_help()
    )
    calls = []
    monkeypatch.setattr(
        serve, "serve", lambda root, **kwargs: calls.append((root, kwargs))
    )
    assert cli.main(["serve", "--practice", "--no-browser"]) == 0
    practice, kw = calls[0]
    assert (
        practice != root and kw["practice"] and kw["project"].parent == practice.parent
    )
    with client(studio.handler(practice, kw["project"], True)) as call:
        page = call("/")
        assert all(
            x in page
            for x in ("我的技能", "套装", "操作记录", "找 Skill")
        )
        assert "GitHub" in call("/discover.js")
        call("/api/market-camp", {"refresh": True}, code=400)
        assert "studio.js" in page and "/inspect" not in page
        assert "只读盘点" not in page and "查看演示" not in page
        call("/inspect", code=302)
        assert call.location == "/#library"
        data = call("/api/state")
        assert data["practice"] and data["library"] == []
        source = data["examples"][0]
        entry = call("/api/local", {"source": source})["item"]
        call(
            "/api/profile",
            {
                "name": "日常",
                "skills": [entry["key"]],
                "agents": ["codex", "claude-code"],
            },
        )
        call("/api/project", {"project": str(project)}, code=400)
        call("/api/project", {"project": data["suggested"]})
        plan = call(
            "/api/install-plan", {"project": data["suggested"], "profile": "日常"}
        )["plan"]
        result = call("/api/apply-plan", {"plan_id": plan["id"]})
        assert len(result["record"]["created"]) == 2
        assert not load_registry(root) and not list(project.iterdir())
        call("/api/undo", {"record_id": result["record"]["id"]})
    with client(inspector_http.handler_for(root, project)) as view:
        assert "查看演示" in view("/") and "studio.js" not in view("/")
        assert "function redacted" in view("/report.js")
        view("/api/single-apply", {}, code=404)
        view("/api/local", {"source": source}, code=404)
    observe(
        "GUIDE",
        practice=data["practice"],
        adapters=len(plan["actions"]),
        readonly_write=view.last_status,
        project_isolated=not list(project.iterdir()),
    )


def test_guide_served_assets_and_contract(lab):
    from skillhub.studio import handler

    root, project = lab
    with client(handler(root, project)) as call:
        code = call("/studio.js")
        assert "确认安装" in code and "撤销本次安装" in code
        discovery = call("/discover.js")
        assert (
            "GitHub" in discovery
            and "market-preview" in discovery
            and "market-import" in discovery
        )
        assert "添加本地 Skill" in code and "read-skill" in code
        assert "@media" in call("/studio.css")
        call("/inspect", code=302)
        assert call.location == "/#library"
        assert "安装检查" in code and "历史报告" in code
        assert "只读盘点" not in code and 'location.assign("/inspect")' not in code
        assert "report.js" in call("/")
        assert "function redacted" in call("/report.js")
        assert "function redacted" not in call("/inspect.js")


def test_restore_failed_record_does_not_strand_links(lab, monkeypatch):
    from skillhub import install_planner, library

    root, project = lab
    library.register(root, root.parent / "notes")
    library.create_profile(root, "test", ["notes"], ["codex", "claude-code"])
    library.associate(root, project)
    original = load_state(root)
    plan = install_planner.create_install_plan(
        root, root, project, scope="profile", profile_name="test"
    )

    def fail(*a):
        raise OSError("test record persistence failure")

    monkeypatch.setattr(install_planner, "save_change_record", fail)
    with pytest.raises(OSError):
        install_planner.apply_install_plan(root, plan.id, approved=True)
    assert not list(project.glob("*/skills/*"))
    assert load_state(root) == original


def test_github_limits_and_links(monkeypatch):
    from skillhub import github
    import stat

    info = zipfile.ZipInfo("pkg/sub/link")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(ValueError):
        github.inspect_archive(archive({"pkg/SKILL.md": "ok", info: "dest"}))
    monkeypatch.setattr(github, "MAX_EXPANDED", 6)
    with pytest.raises(ValueError):
        github.inspect_archive(archive({"pkg/SKILL.md": "more-than-six"}))


def test_guide_busy_port_shows_recovery(lab):
    from skillhub.studio import handler

    root, project = lab
    with ThreadingHTTPServer(("127.0.0.1", 0), handler(root, project)) as used:
        with pytest.raises(SystemExit, match="--port 0"):
            serve.serve(root, port=used.server_port, open_browser=False)


def test_restore_undo_write_failure(lab, monkeypatch):
    from skillhub import install_planner
    from skillhub.studio import handler

    root, project = lab
    with client(handler(root, project)) as call:
        args = configure(call, root, project)
        plan = call("/api/install-plan", args)["plan"]
        record = call("/api/apply-plan", {"plan_id": plan["id"]})["record"]
        original = load_state(root)
        ident = {"record_id": record["id"]}

        def fail(*args):
            raise OSError("test rollback persistence failure")

        with monkeypatch.context() as patch:
            patch.setattr(install_planner, "save_change_record", fail)
            call("/api/undo", ident, code=400)
        assert load_state(root) == original
        assert call("/api/verify", ident)["verification"]["undo_available"]
        for item in record["created"]:
            assert Path(item["path"]).is_symlink()
        call("/api/undo", ident)
        assert not list(project.glob("*/skills/*"))


def test_assign_overlapping_sets_name_the_actual_change(lab):
    from skillhub.studio import handler

    root, project = lab
    with client(handler(root, project)) as call:
        args = configure(call, root, project)
        call("/api/profile", {"name": "基础", "skills": ["notes"], "agents": ["codex"]})
        records = []
        for name in ["基础", "写作"]:
            plan = call("/api/install-plan", dict(args, profile=name))["plan"]
            records.append(call("/api/apply-plan", {"plan_id": plan["id"]})["record"])
        snapshot = call("/api/state")
        names = {r["id"]: r.get("profile") for r in snapshot["records"]}
        assert names[records[1]["id"]] == "写作"
        assert len(records[1]["created"]) == len(records[1]["unchanged"]) == 1
        assert snapshot["projects"][0]["drift"] == {"missing": 0, "extra": 0}
        call("/api/undo", {"record_id": records[0]["id"]}, code=400)
        for record in reversed(records):
            call("/api/undo", {"record_id": record["id"]})
        assert not list(project.glob("*/skills/*"))
        assert not load_state(root)["projects"][str(project)]["profiles"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))


def bundle_fixture(root, *names):
    from skillhub import library

    for key in names:
        library.register(root, root.parent / key)


def bundle_addition(state, name, *keys):
    profile = next(p for p in state["profiles"] if p["name"] == name)
    return {
        "name": name,
        "revision": profile["revision"],
        "items": [
            {
                "key": key,
                "id": next(
                    i["id"] for i in state["catalog"]["items"] if key in i["keys"]
                ),
            }
            for key in keys
        ],
    }


def test_bundle_origin_link_counts_and_protection(lab):
    from skillhub.studio import manage, snapshot

    root, project = lab
    bundle_fixture(root, "notes", "checks")
    old = root / "profiles" / "legacy.yaml"
    old.write_text("# keep\nname: legacy\nenable: [notes]\nadapters: [codex]\n")
    before = old.read_bytes()
    record_apply(root, project, "legacy", "today")
    manage(
        root, "profile", dict(name="日常", skills=["notes"], agents=["codex"]), False
    )
    snap = snapshot(root, project, False)
    legacy, mine = sorted(snap["profiles"], key=lambda p: p["name"])
    assert legacy["managed"] is False and legacy["linked"] == 1
    assert mine["managed"] is True and mine["linked"] == 0
    with pytest.raises(ValueError, match="复制"):
        manage(root, "profile-add", bundle_addition(snap, "legacy", "checks"), False)
    assert old.read_bytes() == before and not list(project.iterdir())


def test_bundle_first_empty_then_add_and_use(lab):
    from skillhub.studio import handler

    root, project = lab
    with client(handler(root, project)) as call:
        call(
            "/api/profile",
            {"name": "研读", "skills": [], "agents": ["codex"], "empty": True},
        )
        mine = call("/api/state")["profiles"]
        assert len(mine) == 1 and mine[0]["managed"] and not mine[0]["skills"]
        call("/api/project", {"project": str(project)})
        args = {"project": str(project), "profile": "研读"}
        call("/api/install-plan", args, code=400)
        for key in ["notes", "checks"]:
            call("/api/local", {"source": str(root.parent / key)})
        before = (root / "state.yaml").read_bytes()
        change = bundle_addition(call("/api/state"), "研读", "notes", "checks")
        call("/api/profile-add", change, origin="https://example.invalid", code=403)
        added = call("/api/profile-add", change)
        assert added["added"] == 2 and not list(project.iterdir())
        assert (root / "state.yaml").read_bytes() == before
    with client(handler(root, project)) as call:
        state = call("/api/state")
        assert (
            state["profiles"][0]["skills"] == ["notes", "checks"]
            and not state["records"]
        )
        plan = call("/api/install-plan", args)["plan"]
        assert len(plan["actions"]) == 2 and not list(project.iterdir())
        r = call("/api/apply-plan", {"plan_id": plan["id"]})["record"]
        assert len(r["created"]) == 2
        call("/api/local", {"source": str(root.parent / "other")})
        latest = call("/api/state")
        assert latest["profiles"][0]["linked"] == 1
        call("/api/profile-add", bundle_addition(latest, "研读", "other"), code=400)
    with client(handler(root, project)) as call:
        call("/api/undo", {"record_id": r["id"]})
        assert all(not Path(link["path"]).is_symlink() for link in r["created"])
        assert call("/api/state")["profiles"][0]["skills"] == ["notes", "checks"]


def test_bundle_add_once_per_source_and_to_multiple_lists(lab):
    from skillhub.studio import manage, snapshot

    root, project = lab
    bundle_fixture(root, "notes", "checks", "other")
    for name in ["one", "two"]:
        manage(
            root, "profile", dict(name=name, skills=["notes"], agents=["codex"]), False
        )
    file = root / "profiles" / "one.yaml"
    before = file.read_bytes()
    snap = snapshot(root, project, False)
    args = bundle_addition(snap, "one", "checks")
    manage(root, "profile-add", args, False)
    assert any(p.read_bytes() == before for p in (root / "backups").glob("*-one.yaml"))
    manage(root, "profile-add", bundle_addition(snap, "two", "checks"), False)
    after = file.read_bytes()
    with pytest.raises(ValueError, match="变化"):
        manage(root, "profile-add", bundle_addition(snap, "one", "other"), False)
    snap = snapshot(root, project, False)
    for keys in [("checks",), ("other", "notes"), ("other", "other"), ()]:
        with pytest.raises(ValueError):
            manage(root, "profile-add", bundle_addition(snap, "one", *keys), False)
    assert after == file.read_bytes()
    assert all(p["skills"] == ["notes", "checks"] for p in snap["profiles"])


@pytest.mark.parametrize(
    "change",
    [
        "alias",
        "missing",
        "symlink",
        "traversal",
        "source",
        "linked",
        "practice",
        "ledger",
        "injection",
        "plugin",
    ],
)
def test_bundle_invalid_or_changed_inputs_write_nothing(lab, change):
    from skillhub.studio import manage, snapshot

    root, project = lab
    bundle_fixture(root, "notes", "checks")
    manage(root, "profile", dict(name="one", skills=["notes"], agents=["codex"]), False)
    args = bundle_addition(snapshot(root, project, False), "one", "checks")
    path = root / "profiles" / "one.yaml"
    if change in ("alias", "plugin"):
        target = root.parent / "notes"
        if change == "plugin":
            target = root.parent / "plugins" / "cache" / "cached"
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("# example")
        reg = root / "registry.yaml"
        data = yaml.safe_load(reg.read_bytes())
        data["skills"]["checks"]["source"] = str(target)
        reg.write_text(yaml.safe_dump(data))
        args = bundle_addition(snapshot(root, project, False), "one", "checks")
    elif change == "missing":
        (root.parent / "checks" / "SKILL.md").rename(root.parent / "gone.md")
    elif change == "symlink":
        saved = root.parent / "original"
        path.rename(saved)
        path.symlink_to(saved)
    elif change == "traversal":
        args["name"] = "../profiles/one"
    elif change == "source":
        args["items"][0]["id"] = "0" * 64
    elif change == "linked":
        record_apply(root, project, "one", "just now")
    elif change == "ledger":
        (root / "state.yaml").write_text("projects: []")
    elif change == "injection":
        args["agents"] = ["other"]
    original = path.read_bytes()
    with pytest.raises((ValueError, SystemExit)):
        manage(root, "profile-add", args, change == "practice")
    assert path.read_bytes() == original and not list(project.iterdir())


def test_bundle_practice_isolated_and_plans_require_new_preview(lab):
    from skillhub.studio import manage, snapshot

    root, project = lab
    bundle_fixture(root, "notes", "checks")
    manage(root, "profile", dict(name="one", skills=["notes"], agents=["codex"]), False)
    manage(root, "project", dict(project=str(project)), False)
    plan = manage(
        root, "install-plan", dict(project=str(project), profile="one"), False
    )["plan"]
    manage(
        root,
        "profile-add",
        bundle_addition(snapshot(root, project, False), "one", "checks"),
        False,
    )
    with pytest.raises((SystemExit, ValueError)):
        manage(root, "apply-plan", dict(plan_id=plan["id"]), False)
    assert not list(project.iterdir())
    sample = root.parent / "示例来源" / "sample"
    sample.mkdir(parents=True)
    (sample / "SKILL.md").write_text("# example")
    manage(root, "local", {"source": str(sample)}, True)
    manage(
        root,
        "profile",
        dict(name="demo", skills=[], agents=["codex"], empty=True),
        True,
    )
    manage(
        root,
        "profile-add",
        bundle_addition(snapshot(root, project, True), "demo", "sample"),
        True,
    )
    assert next(
        p for p in snapshot(root, project, True)["profiles"] if p["name"] == "demo"
    )["skills"] == ["sample"]


def test_bundle_blank_rejects_cli_and_non_explicit_creation(lab):
    from skillhub.studio import manage
    from skillhub.config import load_profile

    root, project = lab
    args = dict(name="新建", skills=[], agents=["codex"])
    with pytest.raises(ValueError):
        manage(root, "profile", args, False)
    manage(root, "profile", dict(args, empty=True), False)
    with pytest.raises(SystemExit):
        cli.apply_profile(root, load_profile(root, "新建"), project)
    assert not list(project.iterdir())
