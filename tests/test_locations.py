"""Single-skill acceptance. Every write goes to a disposable user directory."""

import json
import os
import sys
from pathlib import Path

import pytest

from skillhub import library, studio
from skillhub.bootstrap import initialize
from skillhub.config import load_registry


def observe(key, **values):
    if target := os.getenv("SKILLHUB_TEST_RESULTS"):
        (Path(target) / (key + ".json")).write_text(json.dumps(values))


def isolate_home(home, monkeypatch):
    # Resolve Playwright's bundled browser cache before redirecting the test HOME.
    if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
        if sys.platform == "darwin":
            cache = Path.home() / "Library/Caches"
        else:
            cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(cache / "ms-playwright"))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SKILLHUB_HOME", raising=False)


@pytest.fixture
def lab(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    isolate_home(home, monkeypatch)
    root = home / ".skillhub"
    project = home / "示例 project"
    project.mkdir()
    initialize(root)
    library.associate(root, project)
    source = home / "source" / "notes"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text("# Notes")
    library.register(root, source)
    return root, project, source


def do(root, route, **args):
    return studio.manage(root, route, args, False)


def catalog(root, project=None):
    return studio.snapshot(root, project, False).get("catalog", {})


def linked(base, agent, src, name="notes"):
    dest = base / agent / "skills" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(src)
    return dest


def get_row(root, source):
    return next(x for x in catalog(root)["items"] if x["source"] == str(source))


def test_installed_project_discovery_is_local_bounded_and_read_only(lab):
    root, project, source = lab
    home = root.parent
    base = home / "Documents/CodingProject"
    demo = base / "demo"
    other = base / "team/demo"
    worktree = home / ".codex/worktrees/x/demo"
    vault = home / "Documents/notes"
    for folder in (demo, other, worktree, vault):
        linked(folder, ".agents", source)
    for skip in [
        base / "node_modules/demo",
        base / "a/b/c",
        home / "unrelated/demo",
        base / ".hidden",
    ]:
        linked(skip, ".claude", source)
    (base / "redirect").symlink_to(home / "unrelated/demo", target_is_directory=True)
    (base / "skip/.agents").mkdir(parents=True)
    (base / "skip/.agents/skills").symlink_to(demo / ".agents/skills")
    before = (root / "state.yaml").read_bytes()
    state = studio.snapshot(root, demo, False)
    data = state["catalog"]
    assert {e["project"] for s in data["items"] for e in s["entries"]} == {
        str(x) for x in (demo, other, vault, worktree)
    }
    assert len(next(s for s in data["items"] if s["name"] == "notes")["entries"]) == 4
    assert data["discovery"]["projects"][str(worktree)] == "worktree"
    assert str(project) not in data["discovery"]["projects"]
    assert [p["path"] for p in state["projects"]] == [str(project)]
    assert (root / "state.yaml").read_bytes() == before
    with pytest.raises(ValueError):
        direct(root, other)
    practice = studio.snapshot(root, None, True)["catalog"]
    assert not practice["discovery"]["projects"]
    assert not any(r["project"] == str(other) for r in practice["coverage"])


def test_agent_inventory_and_shared_path(lab):
    root, project, source = lab
    home = root.parent
    linked(home, ".agents", source)
    linked(home, ".workbuddy", source)
    linked(project, ".workbuddy", source)
    linked(home, ".gemini/config", source)
    linked(home, ".kimi-code", source)
    linked(home, ".grok", source)
    linked(home, ".gemini", source)
    hermes = home / ".hermes/skills/topic/notes"
    hermes.parent.mkdir(parents=True)
    hermes.symlink_to(source)
    linked(home, ".grok/bundled", source)
    data = catalog(root)
    row = next(s for s in data["items"] if s["name"] == "notes")
    entries = row["entries"]
    assert len(entries) == 8 and len({e["path"] for e in entries}) == 8
    assert {e["agent"] for e in entries} == {
        "codex",
        "workbuddy",
        "antigravity",
        "kimi-code",
        "grok-build",
        "gemini-cli",
        "hermes",
    }
    shared = next(e for e in entries if e["agent"] == "codex")
    assert set(shared["shared"]) == {
        "antigravity",
        "kimi-code",
        "gemini-cli",
        "grok-build",
    }
    assert not any(e["evidence"] for e in entries)
    assert set(data["manual_agents"]) == {"grok-bot", "kimi-work"}


def test_more_agents_plan_preview_and_undo(lab):
    root, project, source = lab
    targets = do(root, "target-status", scope="global", key="notes")["targets"]
    paths = {
        "workbuddy": ".workbuddy",
        "antigravity": ".gemini/config",
        "kimi-code": ".kimi-code",
        "grok-build": ".grok",
        "gemini-cli": ".gemini",
        "hermes": ".hermes",
    }
    for name, folder in paths.items():
        assert targets[name]["path"] == str(root.parent / folder / "skills/notes")
    for name in ("grok-bot", "kimi-work", "imaginary"):
        assert name not in targets
        with pytest.raises(ValueError):
            direct(root, project, [name])
    args = {"key": "notes", "scope": "global", "agents": list(paths)}
    plan = do(root, "single-plan", **args)["plan"]
    assert all(not Path(a["destination"]).exists() for a in plan["actions"])
    with pytest.raises((ValueError, SystemExit)):
        apply(root, plan)
    rec = apply(root, plan, confirm_global=True)
    assert len(rec["created"]) == len(paths)
    assert all(Path(it["path"]).resolve() == source for it in rec["created"])
    do(root, "undo", record_id=rec["id"], confirm_global=True)
    assert not any(Path(it["path"]).is_symlink() for it in rec["created"])
    plan = direct(
        root,
        project,
        ["codex", "antigravity", "workbuddy", "kimi-code", "grok-build", "gemini-cli"],
    )
    assert len(plan["actions"]) == 5
    rec = apply(root, plan)
    assert len(do(root, "project-scan", project=str(project))["entries"]) == 5
    assert do(root, "verify", record_id=rec["id"])["verification"]["undo_available"]
    assert all(
        (project / d / "skills/notes").is_symlink()
        for d in [".agents", ".codebuddy", ".kimi-code", ".grok", ".gemini"]
    )
    do(root, "undo", record_id=rec["id"])
    assert not any(Path(it["path"]).is_symlink() for it in rec["created"])
    with pytest.raises(ValueError):
        direct(root, project, ["hermes"])


def test_project_discovery_limits_and_new_bundles(lab, monkeypatch):
    from skillhub import project_scan

    root, project, source = lab
    for name in ("a", "b"):
        linked(root.parent / "Projects" / name, ".workbuddy", source)
    monkeypatch.setattr(project_scan, "MAX_PROJECTS", 1)
    data = catalog(root)
    assert data["discovery"]["limited"] and len(data["discovery"]["projects"]) == 1
    do(
        root,
        "profile",
        name="more",
        skills=["notes"],
        agents=["workbuddy", "codex", "antigravity", "kimi-code"],
    )
    plan = do(root, "install-plan", project=str(project), profile="more")["plan"]
    assert len(plan["actions"]) == 3
    result = do(root, "apply-plan", plan_id=plan["id"])["record"]
    assert len(result["created"]) == 3
    do(root, "undo", record_id=result["id"])
    assert (source / "SKILL.md").exists()


def test_new_agent_boundaries(lab):
    root, project, source = lab
    external = root.parent / "external"
    external.mkdir()
    (root.parent / ".workbuddy").symlink_to(external)
    args = {"key": "notes", "scope": "global", "agents": ["workbuddy"]}
    assert (
        do(root, "target-status", **args)["targets"]["workbuddy"]["status"]
        == "unavailable"
    )
    with pytest.raises(ValueError):
        do(root, "single-plan", **args)
    assert not list(external.iterdir())
    for scope in ("global", "project"):
        assert (
            "grok-bot"
            not in do(
                root,
                "target-status",
                scope=scope,
                key="notes",
                project=str(project) if scope == "project" else None,
            )["targets"]
        )
    assert set(studio.snapshot(root, None, True)["catalog"]["agent_names"]) == {
        "codex",
        "claude-code",
    }
    with pytest.raises(ValueError):
        studio.manage(
            root,
            "profile",
            dict(name="manual", skills=["notes"], agents=["grok-bot"]),
            False,
        )
    assert source.is_dir()


def test_map_scope_origin_and_boundaries(lab):
    root, project, source = lab
    home = root.parent
    first = linked(home, ".agents", source)
    linked(home, ".codex", source)
    linked(project, ".claude", source)
    linked(home, ".agents", home / "lost", "lost")
    other = home / ".claude" / "skills" / "notes"
    other.mkdir(parents=True)
    (other / "SKILL.md").write_text("# other")
    data = catalog(root, project)
    assert len(data.get("items", [])) == 2
    item = get_row(root, source)
    assert len(item["entries"]) == 3 and item["key"] == "notes"
    assert {e["scope"] for e in item["entries"]} == {"global", "project"}
    assert {e["agent"] for e in item["entries"]} == {"codex", "claude-code"}
    assert all(
        e["kind"] == "symlink" and e["target"] == str(source) for e in item["entries"]
    )
    assert {str(first)} <= {e["path"] for e in item["entries"]}
    separate = get_row(root, other)
    assert not separate["key"] and separate["entries"][0]["kind"] == "directory"
    assert len(data["issues"]) == 1 and data["issues"][0]["status"] == "broken"
    assert len(load_registry(root)) == 1
    practice, sample = studio.practice_paths()
    initialize(practice)
    assert not studio.snapshot(practice, sample, True)["catalog"]["items"]
    observe(
        "MAP",
        entries=len(item["entries"]),
        separate=len(data["items"]),
        broken=len(data["issues"]),
        manual=not separate["key"],
    )


def test_origin_lock_local_and_snapshot(lab):
    root, project, source = lab
    linked(project, ".claude", source)
    home = root.parent
    linked(home, ".agents", source)
    lock = home / ".agents/.skill-lock.json"
    lock.write_text(
        json.dumps(
            {
                "skills": {
                    "notes": {
                        "source": "dev/notes",
                        "sourceType": "github",
                        "commit": "a" * 40,
                        "sourceUrl": "must-not-leak",
                    }
                }
            }
        )
    )
    item = get_row(root, source)
    glob = next(e for e in item["entries"] if e["scope"] == "global")
    local = next(e for e in item["entries"] if e["scope"] == "project")
    assert glob.get("method") == "skills-lock" and glob["repository"] == "dev/notes"
    assert local["method"] == "unknown"
    assert "must-not-leak" not in json.dumps(item)
    clone = home / "snapshot"
    clone.mkdir()
    (clone / "SKILL.md").write_text("# imported")
    library.register(
        root, clone, repository="example/demo / skills/notes", digest="c" * 64
    )
    remote = get_row(root, clone)
    assert remote["origin"] == "github" and remote["repository"] == "example/demo"
    assert item["origin"] == "local"
    observe(
        "ORIGIN",
        lock=glob["method"] == "skills-lock",
        unknown=local["method"] == "unknown",
        github=remote["origin"] == "github",
        redacted="must-not-leak" not in json.dumps(item),
    )


def test_version_evidence(lab):
    root, project, source = lab
    mark = source / "SKILL.md"
    assert get_row(root, source).get("version", {}).get("value") is None
    mark.write_text("---\nmetadata:\n  version: '1.1'\n---\nOne\n")
    first = get_row(root, source)
    v = first.get("version", {})
    assert v.get("value") == "1.1" and v["change"] == "unknown"
    do(root, "remember", item=first["id"], digest=v["digest"])
    assert get_row(root, source)["version"]["change"] == "same"
    mark.write_text(mark.read_text() + "two\n")
    edit = get_row(root, source)["version"]
    assert edit["change"] == "content"
    with pytest.raises(ValueError):
        do(root, "remember", item=first["id"], digest=v["digest"])
    mark.write_text("---\nversion: '1.2'\n---\ntext")
    version = get_row(root, source)["version"]
    assert version["change"] == "version" and version["previous"]["value"] == "1.1"
    mark.write_text("No declared version")
    (source / "skill.contract.yaml").write_text("version: 2.7.0\nschema_version: 4")
    assert get_row(root, source)["version"]["value"] == "2.7.0"
    (source / "skill.contract.yaml").write_text("schema_version: 5")
    absent = get_row(root, source)["version"]
    assert not absent["value"]
    observe(
        "VERSION",
        initial=v["change"],
        version=version["value"],
        changed=version["change"],
        edited=edit["change"],
        unspecified=not absent["value"],
    )


def direct(root, project, agents=None):
    args = dict(
        scope="project", key="notes", project=str(project), agents=agents or ["codex"]
    )
    return do(root, "single-plan", **args)["plan"]


def apply(root, plan, **args):
    return do(root, "single-apply", plan_id=plan["id"], confirmed=True, **args)[
        "record"
    ]


def test_agent_owns_source_others_only_get_links(lab):
    root, project, _ = lab
    source = root.parent / ".claude/skills/article"
    source.mkdir(parents=True)
    marker = source / "SKILL.md"
    marker.write_text("# Article")
    library.register(root, source)
    # A relative link and a second link through it must resolve to one row.
    via = linked(project, ".claude", os.path.relpath(source, project / ".claude/skills"), "article")
    chain = linked(project, ".agents", via, "article")
    row = get_row(root, source)
    entries = {e["path"]: e for e in row["entries"]}
    assert row["source_state"] == "directory"
    assert entries[str(source)]["kind"] == "directory"
    assert entries[str(chain)]["via_link"] and not entries[str(via)]["via_link"]
    assert {e["target"] for e in row["entries"]} == {str(source)}
    args = dict(scope="global", key="article")
    choices = do(root, "target-status", **args)["targets"]
    assert choices["claude-code"] == dict(status="original", path=str(source))
    path = Path(choices["workbuddy"]["path"])
    plan = do(root, "single-plan", **args, agents=["workbuddy"])["plan"]
    assert not path.exists() and not path.is_symlink()
    assert plan["actions"][0]["source"] == str(source)
    rec = apply(root, plan, confirm_global=True)
    assert path.is_symlink() and path.readlink() == source
    marker.write_text("# Updated once")
    for install in (chain, via, path):
        assert (install / "SKILL.md").read_text() == "# Updated once"
    do(root, "undo", record_id=rec["id"], confirm_global=True)
    assert not path.is_symlink() and marker.is_file() and chain.resolve() == source


@pytest.mark.parametrize("original", [True, False])
def test_alternate_codex_installation_reuses_existing_source(lab, original):
    root, project, source = lab
    earlier = root.parent / ".codex/skills/notes"
    if original:
        earlier.parent.mkdir(parents=True)
        source.rename(earlier)
        source.symlink_to(earlier)
    else:
        linked(root.parent, ".codex", source)
    args = dict(key="notes", scope="global")
    target = do(root, "target-status", **args)["targets"]["codex"]
    assert target["status"] == ("original" if original else "linked")
    assert target["path"] == str(earlier)
    with pytest.raises(ValueError, match="同一真源"):
        do(root, "single-plan", agents=["codex"], **args)
    assert not (root.parent / ".agents").exists()
    assert direct(root, project)["actions"][0]["action"] == "create"
    other = do(root, "single-plan", agents=["claude-code"], **args)["plan"]
    assert other["actions"][0]["action"] == "create"


def test_other_path_rechecked_before_creating_another_link(lab):
    root, project, source = lab
    plan = direct(root, project, ["workbuddy"])
    existing = linked(project, ".workbuddy", source)
    with pytest.raises(ValueError, match="同一真源"):
        apply(root, plan)
    assert existing.resolve() == source and not (project / ".codebuddy").exists()


def test_linked_manifest_not_labelled_as_original(lab):
    root, _, source = lab
    linked(root.parent,".claude",source)
    marker = source / "SKILL.md"
    other = marker.rename(source / "main.md")
    marker.symlink_to(other)
    row = get_row(root, source)
    assert row["source_state"] == "linked-file" and not row["manageable"]
    assert row["entries"][0]["linked_file"] is True
    other.rename(source / "gone.md")
    assert get_row(root, source)["source_state"] == "unavailable"


def test_source_and_link_roles_are_visible_before_installing():
    js = (studio.WEB / "studio.js").read_text()
    library_view = js[js.index("function libraryView(") : js.index("function bundlesView(")]
    assert "Skill / 真源目录" in library_view and "sourceIdentity(s)" in library_view
    assert "linkSummary(s, entries," in library_view and "sourceFacts(s)" in js
    assert "直接使用真源" in js and "通过软链接" in js
    select = js[js.index("function singleDialog(") : js.index("function singlePreview(")]
    assert "sourcePanel(s)" in select and "新建软链接" in select
    assert "仅建软链接" in js and "不复制" in js



def test_direct_agent_and_plan(lab):
    root, project, source = lab
    before = len(list(project.iterdir()))
    plan = direct(root, project)
    assert len(plan["actions"]) == 1 and not list(project.iterdir())
    with pytest.raises((ValueError, SystemExit)):
        do(root, "single-apply", plan_id=plan["id"])
    result = apply(root, plan)
    assert result["status"] == "verified"
    assert not (project / ".claude").exists()
    link = project / ".agents/skills/notes"
    assert link.is_symlink() and link.resolve() == source
    item = get_row(root, source)
    assert item["entries"][0]["method"] == "hub"
    with pytest.raises((ValueError, SystemExit)):
        apply(root, plan)
    stale = direct(root, project, ["claude-code"])
    (source / "SKILL.md").write_text("edited")
    with pytest.raises((ValueError, SystemExit)):
        apply(root, stale)
    conflict = project / ".claude/skills/notes"
    conflict.mkdir(parents=True)
    plan2 = direct(root, project, ["codex", "claude-code"])
    assert plan2["conflicts"]
    with pytest.raises((ValueError, SystemExit)):
        apply(root, plan2)
    assert conflict.is_dir() and not conflict.is_symlink()
    with pytest.raises((ValueError, SystemExit)):
        direct(root, root.parent / "source")
    with pytest.raises((ValueError, SystemExit)):
        direct(root, project, ["unknown"])
    observe(
        "DIRECT",
        before=before,
        created=len(result["created"]),
        other=(project / ".claude/skills/notes").is_symlink(),
        blocked=bool(plan2["conflicts"]),
    )


def test_global_separate_consent(lab):
    root, project, source = lab
    args = {"key": "notes", "scope": "global", "agents": ["claude-code"]}
    plan = do(root, "single-plan", **args)["plan"]
    assert plan["requires_global_approval"] and plan["project"] == str(root.parent)
    link = root.parent / ".claude/skills/notes"
    assert not link.exists()
    for flag in (False, "true", 1):
        with pytest.raises((ValueError, SystemExit)):
            apply(root, plan, confirm_global=flag)
    extra_confirm = not link.exists()
    rec = apply(root, plan, confirm_global=True)
    assert rec["scope"] == "global" and link.is_symlink() and link.resolve() == source
    with pytest.raises((ValueError, SystemExit)):
        studio.manage(root, "single-plan", args, True)
    with pytest.raises((ValueError, SystemExit)):
        do(root, "single-plan", **args, project=str(project))
    with pytest.raises((ValueError, SystemExit)):
        direct(root, root.parent)
    assert not list(project.iterdir())
    observe(
        "GLOBAL",
        extra_confirm=extra_confirm,
        created=len(rec["created"]),
        practice_blocked=not list(project.iterdir()),
    )


def test_undo_after_restart_and_drift(lab):
    root, project, source = lab
    old = linked(project, ".claude", source)
    rec = apply(root, direct(root, project, ["codex", "claude-code"]))
    new = project / ".agents/skills/notes"
    rid = dict(record_id=rec["id"])
    assert studio.snapshot(root, None, False)["records"][0]["id"] == rec["id"]
    assert do(root, "verify", **rid)["verification"]["undo_available"]
    do(root, "undo", **rid)
    assert old.is_symlink() and not new.exists() and source.is_dir()
    plan = do(root, "single-plan", scope="global", key="notes", agents=["codex"])[
        "plan"
    ]
    global_rec = apply(root, plan, confirm_global=True)
    glob = root.parent / ".agents/skills/notes"
    args = dict(record_id=global_rec["id"])
    with pytest.raises((ValueError, SystemExit)):
        do(root, "undo", **args)
    with pytest.raises((ValueError, SystemExit)):
        studio.manage(root, "undo", dict(args, confirm_global=True), True)
    assert glob.exists()
    do(root, "undo", **args, confirm_global=True)
    assert not glob.exists()
    r = apply(root, direct(root, project))
    new.unlink()
    new.mkdir()
    with pytest.raises((ValueError, SystemExit)):
        do(root, "undo", record_id=r["id"])
    assert new.is_dir() and not new.is_symlink()
    observe(
        "UNDO",
        kept=len(rec["unchanged"]),
        removed=len(rec["created"]),
        protected=new.is_dir(),
    )


def test_direct_alongside_profile_and_later_uses(lab):
    from skillhub import serve

    root, project, source = lab
    other = root.parent / "other"
    other.mkdir()
    (other / "SKILL.md").write_text("# other")
    library.register(root, other)
    library.create_profile(root, "set", ["other"], ["codex"])
    plan = do(root, "install-plan", project=str(project), profile="set")["plan"]
    do(root, "apply-plan", plan_id=plan["id"])
    rec = apply(root, direct(root, project))
    current = serve.build_state(root)["projects"][0]
    assert current["drift"] == {"missing": 0, "extra": 0}
    library.create_profile(root, "uses-notes", ["notes"], ["codex"])
    plan = do(root, "install-plan", project=str(project), profile="uses-notes")["plan"]
    later = do(root, "apply-plan", plan_id=plan["id"])["record"]
    with pytest.raises((ValueError, SystemExit)):
        do(root, "undo", record_id=rec["id"])
    assert (project / ".agents/skills/notes").is_symlink()
    do(root, "undo", record_id=later["id"])
    do(root, "undo", record_id=rec["id"])
    assert (project / ".agents/skills/other").is_symlink()


def test_direct_keep_local_origin(lab):
    root, project, _ = lab
    src = project / ".agents/skills/tools"
    src.mkdir(parents=True)
    (src / "SKILL.md").write_text("# tools")
    item = get_row(root, src)
    do(root, "adopt", item=item["id"], key="tools")
    plan = do(
        root,
        "single-plan",
        scope="project",
        key="tools",
        project=str(project),
        agents=["codex", "claude-code"],
    )["plan"]
    assert [a["action"] for a in plan["actions"]] == ["keep", "create"]
    record = apply(root, plan)
    do(root, "undo", record_id=record["id"])
    assert src.is_dir() and not src.is_symlink()


def test_map_missing_targets(lab):
    root, project, _ = lab
    missing = root.parent / "old-project"
    missing.mkdir()
    library.associate(root, missing)
    missing.rmdir()
    library.associate(root, root.parent)
    state = studio.snapshot(root, project, False)
    assert [p["path"] for p in state["projects"]] == [str(project)]
    assert len(state["inactive_projects"]) == 1
    assert state["inactive_projects"][0]["path"] == str(missing)


def test_version_git_history_and_remote(lab, monkeypatch):
    import io
    import shutil
    import subprocess
    import zipfile

    from skillhub import github

    root, _, source = lab
    if shutil.which("git"):

        def git(*args):
            subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "commit.gpgsign=false",
                    "-c",
                    "user.name=QA",
                    "-c",
                    "user.email=qa@example.invalid",
                    *args,
                ],
                cwd=source,
                check=True,
                capture_output=True,
            )

        git("init", "-q")
        for version in ("1.0", "2.0"):
            (source / "SKILL.md").write_text(f"---\nversion: {version}\n---\ntext")
            git("add", "SKILL.md")
            git("commit", "-qm", "test revision")
        h = do(root, "version-history", item=get_row(root, source)["id"])["history"]
        assert [r["value"] for r in h] == ["2.0", "1.0"]
    fixture = root.parent / "remote"
    fixture.mkdir()
    (fixture / "SKILL.md").write_text("---\nversion: 1.0\n---\ndraft")
    library.register(
        root, fixture, repository="account/example / skills/remote", digest="a" * 64
    )
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr(
            "demo-main/skills/remote/SKILL.md", "---\nversion: 2.0\n---\nchanged"
        )
    called = []

    def get(repo):
        called.append(repo)
        return raw.getvalue()

    monkeypatch.setattr(github, "download", get)
    row = get_row(root, fixture)
    assert not called
    assert do(root, "upstream", item=row["id"])["remote"]["value"] == "2.0"
    assert (
        called == ["account/example"]
        and get_row(root, fixture)["version"]["value"] == "1.0"
    )
    with pytest.raises(ValueError):
        do(root, "upstream", item=get_row(root, source)["id"])


def test_version_baselines_show_previous_iterations(lab):
    root, _, source = lab
    mark = source / "SKILL.md"
    for version in ("1.1", "1.2", "1.3"):
        mark.write_text(f"---\nversion: '{version}'\n---\nBody")
        item = get_row(root, source)
        do(root, "remember", item=item["id"], digest=item["version"]["digest"])
    stored = get_row(root, source)["version"]
    assert stored["change"] == "same"
    assert [r["value"] for r in stored.get("records", [])] == ["1.3", "1.2", "1.1"]
    assert "最近保存的版本" in (studio.WEB / "studio.js").read_text()


def test_library_host_receipts_are_specific_and_optional(lab):
    root, project, source = lab
    first = linked(root.parent, ".agents", source)
    second = linked(root.parent, ".codex", source)
    third = linked(project, ".claude", source)
    assert all(e["evidence"] is None for e in get_row(root, source)["entries"])
    path = root / ".skillhub/observations.json"
    path.parent.mkdir(exist_ok=True)
    base = {
        "path": str(first),
        "source": str(source),
        "agent": "codex",
        "level": "executed",
        "observed_at": "2025-01-01T00:00:00+00:00",
        "expires_at": "2099-01-01T00:00:00+00:00",
    }
    path.write_text(
        json.dumps(
            [
                base,
                dict(base, path=str(second), source="different"),
                dict(base, path=str(second), agent="claude-code"),
                dict(base, path=str(third), agent="claude-code", level="recognized"),
            ]
        )
    )
    entries = {e["path"]: e["evidence"] for e in get_row(root, source)["entries"]}
    assert entries[str(first)]["label"] == "有运行记录"
    assert entries[str(second)] is None
    assert entries[str(third)]["label"] == "宿主已识别"
    path.write_text(json.dumps([dict(base, expires_at="2025-02-01T00:00:00+00:00")]))
    assert get_row(root, source)["entries"][0]["evidence"]["label"] == "记录已过期"
    path.write_text("{")
    assert catalog(root)["observation_warnings"]
    assert all(e["evidence"] is None for e in get_row(root, source)["entries"])


def test_library_different_sources_for_the_same_name(lab):
    root, project, source = lab
    linked(root.parent, ".agents", source)
    linked(root.parent, ".codex", source)
    linked(project, ".claude", source)
    assert catalog(root)["collisions"] == []
    other = root.parent / ".claude/skills/notes"
    other.mkdir(parents=True)
    (other / "SKILL.md").write_text("# Other")
    collisions = catalog(root)["collisions"]
    assert len(collisions) == 1 and collisions[0]["name"] == "notes"
    assert set(collisions[0]["sources"]) == {str(source), str(other)}
    assert len(get_row(root, source)["entries"]) == 3


def test_view_library_controls():
    js = (studio.WEB / "studio.js").read_text()
    fields = all(
        label in js
        for label in [
            "安装方式",
            "版本记录",
            "真实来源",
            "全局安装",
            "项目安装",
            "全局和项目都已安装",
            "查看项目安装",
            "软链接",
            "安装到…",
            "加入技能库",
            "操作",
            "预览安装",
            "查看路径",
            "未确认安装方式",
            "检查 GitHub 版本",
        ]
    )
    preview = "single-plan" in js and "single-apply" in js and "confirm_global" in js
    history = "撤销本次安装" in js and "记录当前版本" in js
    assert fields and preview and history
    assert "项目入口" not in js and "全局入口" not in js
    compact = "".join(js.split())
    assert 'scopeOption("project","项目安装"' in compact
    assert 'scopeOption("global","全局安装"' in compact
    entry_code = js[
        js.index("function paths(s, scope)") : js.index(
            "function filter()", js.index("function paths(s, scope)")
        )
    ]
    assert "methodName(e)" in entry_code and "e.path" in entry_code
    observe("VIEW", library=fields, preview=preview, history=history)


def test_path_footer_and_library_have_one_ordered_action_set():
    js = (studio.WEB / "studio.js").read_text()
    view = js[js.index("function libraryView()") : js.index("function bundlesView()")]
    paths = js[js.index("function inspectPaths(") : js.index("function versionShortcut(")]
    actions = js[js.index("function skillActions(") : js.index("function inspectPaths(")]
    assert "skillActions(s, filters)" in view and "skillActions(s, filters," in paths
    assert '"rowTools"' in actions and '"decisionBar pathActions"' in actions
    assert '"skillIdentity"' in view and "reviewBadge(" not in view
    assert 'btn("阅读",' not in view and '"查看 Skill"' not in js
    assert '"阅读与安装"' not in view and view.count('"操作"') == 1
    order = ['"查看与学习"', "installManager(", "healthButton("]
    assert '"健康体检"' in actions
    assert all(actions.count(x) == 1 for x in order)
    assert sorted(order, key=actions.index) == order
    for raw in ("版本记录", "查看路径", "singleButton(", "joinButton(", "reviewBadge("):
        assert raw not in actions
    for section in ("function installedSkillRow(", "function projectDetails("):
        assert "skillActions(" in js.split(section)[1].split("\n}")[0]
    assert "s.available&&btn(" in "".join(actions.split())
    assert "browse.project" in view and "browse.agent" in view


def test_install_menu_is_scoped_and_does_not_apply_changes():
    js = (studio.WEB / "studio.js").read_text()
    dialog = js[js.index("function installManager(") : js.index("function skillActions(")]
    assert '"安装管理"' in dialog and "showModal()" in dialog
    assert "api(" not in dialog and "single-apply" not in dialog
    assert '"安装到 Agent 目录"' in dialog
    assert "installed && !back" in dialog
    assert "filters.agent" in dialog and "reviewBadge(" in dialog
    order = ['"查看路径"', "singleButton(", "joinButton(", "reviewBadge("]
    assert sorted(order, key=dialog.index) == order
    assert 'aria-haspopup' in dialog and 'aria-labelledby' in dialog


def test_study_default_is_source_and_shortcuts_have_their_own_tabs():
    import shutil
    import subprocess

    if not shutil.which("node"):
        pytest.skip("Node.js runs the study entry point")
    js = (studio.WEB / "studio.js").read_text()
    entry = js[js.index("function studySkill(") : js.index("function targetProject(")]
    test = """
const assert = require("node:assert/strict");
const noop = () => {}, show = noop, node = noop, box = noop, btn = noop;
const content = {append:noop}, dialogLife = {}, installManager = noop, openSourceAction = noop;
const state={practice:false};
let actual;
function mountStudy(item, options) { actual = options; }
for (const [options, expected] of [
  [{}, "folder"], [{downloaded:true}, "folder"], [{version:true}, "versions"], [{audit:true}, "guide"], [{tab:"notes"},"notes"], [{tab:"activity"},"activity"]
]) {
  studySkill({id:"one", name:"test"}, null, options);
  assert.equal(actual.initial, expected);
  assert.equal(actual.audit, !!options.audit);
}
"""
    subprocess.run(["node", "-"], input=entry + test, text=True, check=True)


def test_versions_are_a_study_tab_with_direct_list_shortcuts():
    app = (studio.WEB / "studio.js").read_text()
    reader = (studio.WEB / "study.js").read_text()
    tabs = reader[:reader.index("function studyFiles(")]
    assert tabs.index('"源文件夹"') < tabs.index('"Skill 详解"') < tabs.index('"版本记录"')
    assert "versionDialog(" not in app
    assert "versionShortcut(s, filters.project, filters.agent)" in app
    assert "versionShortcut(s, path, activeAgent)" in app
    panel = app[app.index("function versionPanel(") : app.index("function singleButton(")]
    assert "finish(" not in panel and "show(" not in panel
    assert all(route in panel for route in ('"remember"', '"version-history"', '"upstream"'))


def test_library_study_and_review_can_return_to_the_same_path():
    js = (studio.WEB / "studio.js").read_text()
    paths = js[js.index("function inspectPaths(") : js.index("function versionShortcut(")]
    assert "modal.scrollTop" in paths and "expanded" in paths
    assert "filters.agent" in js and "backToPaths" in js
    assert "selection.back" in (studio.WEB / "handoff.js").read_text()
    reader = (studio.WEB / "study.js").read_text()
    assert all(label in reader for label in ("主文件", "渐进式加载","流程图","脚本","资源","Skill 详解","源文件夹"))


def test_library_separates_add_install_and_project_management():
    js = (studio.WEB / "studio.js").read_text()
    view = js[js.index("function libraryView()") : js.index("function bundlesView()")]
    header = view[: view.index("const table =")]
    assert '"添加本地 Skill"' in header and "importDialog(" in header
    assert "associate(" not in view and "添加项目目录" not in header
    assert "skillActions(" in view and '"安装与管理"' not in view
    assert '["全局安装", "项目安装"]' in view
    assert 'skillsHeading(' in header and '"我的技能"' in js
    assert '"已下载未安装"' in js and "groups.waiting.length" in js
    assert "本地未安装" not in js and "waitingGroup" not in view
    assert '"安装到其他位置"' in js and 'waiting' in view
    assert '"已安装"' in js and '"未检测到安装"' in view
    matcher = js[js.index("function libraryMatches(") : js.index("const shortName =")]
    assert '"只看 Skill Hub 下载的"' in view and "isDownload(s)" in matcher
    project = js[
        js.index("function installsView(") : js.index("function projectDetails(")
    ]
    assert '"添加项目目录"' in project and "associate(" in project
    assert "installationSummary(state)" in project and "安装单个 Skill" in project
    assert "全局安装" in project and "项目安装" in project and "分发套装" not in project
    assert "globalMatches(" in project and "installedFolders" in project
    assert "otherFolders" in project and 'location.hash === "#projects"' in project
    assert "state.practice" in project and "仅查看" in project
    html = (studio.WEB / "studio.html").read_text()
    nav = html[html.index("<nav ") : html.index("</nav>")]
    assert ">项目安装</a>" not in nav and "项目与分发" not in nav
    names = ["概览", "找 Skill", "我的技能", "套装管理", "操作记录"]
    assert [nav.index(name) for name in names] == sorted(
        nav.index(name) for name in names
    )
    assert 'href="#library"' in nav and nav.count("<a ") == len(names)
    for old in ("#installs", "#projects"):
        assert old not in nav and old in js
    assert "安装管理" not in nav and "本地技能库" not in nav
    add = js[js.index("function importDialog(") : js.index("function bundle(")]
    assert "已加入技能库" in add and "skillActions(item, { project })" in add
    assert "single-apply" not in add and "single-plan" not in add
    assert "尚未安装到项目" not in js
    assert '"分发此 Skill"' not in js and '"导入 Skill"' not in js


def test_project_picker_uses_actual_save_rules(lab):
    root, project, _ = lab
    nested = root / "inside-config"
    nested.mkdir()
    for path in (root, root.parent, nested, None):
        assert not studio.snapshot(root, path, False)["can_add_startup"]
    target = project.parent / "unregistered"
    target.mkdir()
    state = studio.snapshot(root, target, False)
    assert state["can_add_startup"]
    assert all(p["path"] != str(target) for p in state["projects"])


def test_startup_project_discovery_http(lab):
    from test_learner import client

    root, project, _ = lab
    startup = root.parent / "启动项目"
    folder = startup / ".claude/skills/first"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nversion: 1.3\n---\n")
    with client(studio.handler(root, startup)) as call:
        state = call("/api/state")
        item = next(r for r in state["catalog"]["items"] if r["name"] == "first")
        assert all(p["path"] != str(startup) for p in state["projects"])
        call("/api/remember", {"item": item["id"], "digest": item["version"]["digest"]})
        call("/api/adopt", {"item": item["id"], "key": "first"})
        args = {"scope": "project", "key": "first", "agents": ["codex"]}
        call("/api/single-plan", dict(args, project=str(startup)), code=400)
        plan = call("/api/single-plan", dict(args, project=str(project)))["plan"]
        record = call("/api/single-apply", {"plan_id": plan["id"], "confirmed": True})[
            "record"
        ]
        dest = project / ".agents/skills/first"
        assert dest.is_symlink() and dest.resolve() == folder
    with client(studio.handler(root, startup)) as call:
        call("/api/undo", {"record_id": record["id"]})
        assert not dest.is_symlink() and (folder / "SKILL.md").is_file()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))


def test_overlap_folder_reveals_only_the_checked_project_parent(lab, monkeypatch):
    root, project, source = lab
    home = root.parent
    glob = linked(home, ".claude", source)
    candidate = linked(project, ".claude", source)
    other = linked(project, ".agents", source)
    item = get_row(root, source)
    calls = []
    monkeypatch.setattr(studio, "PLATFORM", "darwin")
    monkeypatch.setattr("subprocess.run", lambda argv, **kw: calls.append(argv))
    payload = dict(item=item["id"], path=str(candidate), link=str(candidate.readlink()))
    before = (root / "state.yaml").read_bytes()
    assert do(root, "open-link-folder", **payload)["opened"]
    assert calls == [["/usr/bin/open", "-a", "Finder", str(candidate.parent)]]
    for invalid in (
        dict(payload, path=str(glob)),
        dict(payload, path=str(source)),
        dict(payload, path=str(other)),
        dict(payload, path=str(project)),
        dict(payload, path=str(candidate.parent) + "/../skills/notes"),
        dict(payload, item="gone"),
        dict(payload, extra=True),
        dict(payload, link="not-the-source"),
    ):
        with pytest.raises(ValueError):
            do(root, "open-link-folder", **invalid)
    with pytest.raises(ValueError):
        studio.manage(root, "open-link-folder", payload, True)
    # A new dependent makes the previous recommendation stale.
    dependent = linked(project, ".workbuddy", candidate)
    with pytest.raises(ValueError):
        do(root, "open-link-folder", **payload)
    assert len(calls) == 1
    assert before == (root / "state.yaml").read_bytes()
    assert all(p.is_symlink() and p.resolve() == source for p in [glob, candidate, other, dependent])


def test_overlap_folder_protects_project_source_and_managed_links(lab, monkeypatch):
    root, project, source = lab
    monkeypatch.setattr("subprocess.run", lambda *a, **k: pytest.fail("unexpected open"))
    original = project / ".claude/skills/article"
    original.mkdir(parents=True)
    (original / "SKILL.md").write_text("# Local")
    linked(root.parent, ".claude", original, "article")
    linked(root.parent, ".agents", source)
    rec = apply(root, direct(root, project))
    path = Path(rec["created"][0]["path"])
    for folder, entry, target in ((original, original, ""), (source, path, str(source))):
        with pytest.raises(ValueError):
            do(root, "open-link-folder", item=get_row(root, folder)["id"], path=str(entry), link=target)
    assert original.is_dir() and path.is_symlink()


def test_overlap_review_distinguishes_locations_and_source_copies():
    js = (studio.WEB / "studio.js").read_text()
    view = js[js.index("const projectOverlaps =") : js.index("function viewCoverage(")]
    assert "检查安装重叠" in view and "全局与项目" in view
    assert "项目软链接" in view and "共用一份真源" in view
    assert "copyPath(" not in view and "open-link-folder" in view
    assert '"复制路径"' in js and "未比较脚本" in js
    assert "single-apply" not in view and '"undo"' not in view



def test_overlap_review_matches_actual_agent_name_and_source(lab):
    root, project, source = lab
    linked(root.parent, ".claude", source)
    linked(project, ".claude", source)
    linked(project, ".agents", source)
    linked(project, ".workbuddy", source, "writer")
    entries = get_row(root, source)["entries"]
    matches = [e for e in entries if e.get("overlap")]
    assert len(matches) == 2 and {e["agent"] for e in matches} == {"claude-code"}
    for e in matches:
        review = e["overlap"]
        assert review["reason"] == "check"
        assert len(review["other"]) == 1
        assert entries[review["other"][0]]["scope"] != e["scope"]


@pytest.mark.parametrize(
    "case", ["shared", "alias", "other-source", "only-project", "only-global", "broken"]
)
def test_overlap_review_skips_unrelated_positions(lab, case):
    root, project, source = lab
    if case != "only-project":
        linked(root.parent, ".agents", source)
    if case == "shared":
        linked(project, ".kimi-code", source)
    if case == "alias":
        linked(project, ".agents", source, "another")
    if case == "other-source":
        other = root.parent / "elsewhere" / "notes"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text("# notes")
        linked(project, ".agents", other)
    if case == "only-project":
        linked(project, ".agents", source)
    if case == "broken":
        linked(project, ".agents", source / "missing")
    data = catalog(root)
    assert not any(e.get("overlap") for s in data["items"] for e in s["entries"])
    if case == "broken":
        assert data["issues"][0]["status"] == "broken"


def test_overlap_review_protects_chain_across_distinct_projects(lab):
    root, project, source = lab
    home = root.parent
    relative = Path(os.path.relpath(source, project / ".claude" / "skills"))
    critical = linked(project, ".claude", relative)
    hop = home / "indirect"
    hop.symlink_to(critical)
    glob = linked(home, ".claude", hop)
    extra = []
    for parent in ("team", "elsewhere"):
        p = home / parent / project.name
        p.mkdir(parents=True)
        library.associate(root, p)
        extra.append(linked(p, ".claude", critical))
    paths = [critical, glob, hop, *extra]
    original = [p.readlink() for p in paths]
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    entries = get_row(root, source)["entries"]
    row = next(e for e in entries if e["path"] == str(critical))
    info = row["overlap"]
    assert info["reason"] == "dependency"
    assert {entries[i]["path"] for i in info["dependents"]} == set(
        map(str, [glob, *extra])
    )
    assert (
        len(
            [
                e
                for e in entries
                if e["scope"] == "project" and e["overlap"]["reason"] == "check"
            ]
        )
        == 2
    )
    assert original == [p.readlink() for p in paths]
    assert all(p.resolve() == source for p in paths)
    assert before == {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_overlap_review_protects_global_link_with_project_dependents(lab):
    root, project, source = lab
    glob = linked(root.parent, ".claude", source)
    linked(project, ".claude", glob)
    entries = get_row(root, source)["entries"]
    g = next(e for e in entries if e["scope"] == "global")["overlap"]
    assert g["reason"] == "dependency"
    assert [entries[i]["project"] for i in g["dependents"]] == [str(project)]


def test_overlap_review_protects_original_and_counts_each_path_once(lab):
    root, project, _ = lab
    directory = project / ".agents" / "skills" / "notes"
    directory.mkdir(parents=True)
    (directory / "SKILL.md").write_text("# actual")
    for agent in [".agents", ".codex"]:
        linked(root.parent, agent, directory)
    entries = get_row(root, directory)["entries"]
    original = [e for e in entries if e["scope"] == "project"]
    assert len(original) == 1 and original[0]["overlap"]["reason"] == "original"
    assert len(original[0]["overlap"]["other"]) == 2


def test_overlap_review_respects_assigned_agent_and_managed_link(lab):
    root, project, source = lab
    from skillhub.config import record_apply

    library.create_profile(root, "kit", ["notes"], ["codex"])
    record_apply(root, project, "kit", "now")
    for agent in (".agents", ".claude"):
        linked(project, agent, source)
        linked(root.parent, agent, source)
    entries = get_row(root, source)["entries"]
    found = {e["agent"]: e["overlap"] for e in entries if e["scope"] == "project"}
    assert found["codex"]["reason"] == "bundle" and found["codex"]["profiles"] == [
        "kit"
    ]
    assert found["claude-code"]["reason"] == "check"
    (project / "skills-lock.json").write_text(
        json.dumps({"skills": {"notes": {"source": "test/notes"}}})
    )
    before = (project / "skills-lock.json").read_bytes()
    rows = get_row(root, source)["entries"]
    entry = next(
        e for e in rows if e["scope"] == "project" and e["agent"] == "claude-code"
    )
    assert entry["overlap"]["reason"] == "managed"
    assert (project / "skills-lock.json").read_bytes() == before


def test_overlap_review_supports_new_sources_without_a_registration(lab):
    root, project, source = lab
    fresh = root.parent / "local" / "example"
    fresh.mkdir(parents=True)
    (fresh / "SKILL.md").write_text("# local")
    for base in (root.parent, project):
        linked(base, ".agents", fresh, "example")
    row = get_row(root, fresh)
    assert not row["key"] and all(
        e["overlap"]["reason"] == "check" for e in row["entries"]
    )
    assert list(load_registry(root)) == ["notes"]


def test_overlap_review_revalidates_chain_when_link_changes(lab):
    from skillhub import locations

    root, project, source = lab
    linked(root.parent, ".agents", source)
    link = linked(project, ".agents", source)
    row = get_row(root, source)
    link.rename(link.with_name("replaced"))
    locations.review_overlap(row, {}, {})
    assert all(e["overlap"]["reason"] == "unverified" for e in row["entries"])


def test_alerts_distinguish_dangling_links_from_unreadable_and_missing_main(
    lab, monkeypatch
):
    root, project, source = lab
    linked(project, ".claude", source / "gone", "broken")
    denied = linked(project, ".agents", source, "denied")
    linked(project, ".agents", source.parent, "empty-folder")
    cycle = project / ".agents/skills/loop"
    cycle.symlink_to("loop")
    no_main = project / ".agents/skills/no-main"
    no_main.mkdir()
    (no_main / "SKILL.md").symlink_to("lost.md")
    real = Path.resolve

    def resolve(p, *a, **kw):
        if p == denied and kw.get("strict"):
            raise PermissionError("test")
        return real(p, *a, **kw)

    monkeypatch.setattr(Path, "resolve", resolve)
    entries = {i["name"]: i for i in catalog(root)["issues"]}
    assert entries["broken"]["status"] == "broken"
    assert entries["loop"]["status"] == "broken"
    assert entries["denied"]["status"] == "unreadable"
    assert entries["empty-folder"]["status"] == "invalid"
    assert entries["no-main"]["status"] == "broken"
    assert entries["no-main"]["path"].endswith("/SKILL.md")
    assert denied.is_symlink() and cycle.is_symlink()


def test_missing_main_has_specific_directory_evidence(lab, monkeypatch):
    root, project, _ = lab
    folder = project / ".claude/skills"
    for name in ("empty", "notes", "outer", "wrong", "unreadable"):
        (folder / name).mkdir(parents=True)
    (folder / "notes/guide.md").write_text("keep")
    (folder / "outer/inside").mkdir()
    (folder / "outer/inside/SKILL.md").write_text("hi")
    (folder / "wrong/SKILL.md").mkdir()
    (folder / "alias").symlink_to("notes")
    (folder / "notes/elsewhere").symlink_to("../outer/inside")
    actual = os.scandir

    def denied(p):
        if p == folder / "unreadable":
            raise PermissionError
        return actual(p)

    monkeypatch.setattr(os, "scandir", denied)
    rows = {e["name"]: e for e in catalog(root)["issues"]}
    assert {k: v["missing"] for k, v in rows.items()} == {
        "empty": "empty",
        "notes": "contents",
        "alias": "contents",
        "outer": "nested",
        "wrong": "type",
        "unreadable": "unknown",
    }
    assert rows["alias"]["target"] == rows["notes"]["target"] == str(folder / "notes")
    assert rows["outer"]["child"] == "inside"
    assert (folder / "notes/guide.md").read_text() == "keep"


def test_alert_folders_use_scanned_directories_never_files(lab, monkeypatch):
    root, project, source = lab
    folder = project / ".agents/skills"
    d = folder / "incomplete"
    d.mkdir(parents=True)
    (folder / "bad file").write_text("do not launch")
    (folder / "shortcut").symlink_to("incomplete")
    broken = linked(project, ".agents", source / "gone", "broken")
    main = folder / "notes/SKILL.md"
    main.parent.mkdir()
    main.symlink_to("missing.md")
    calls = []
    monkeypatch.setattr(studio, "PLATFORM", "darwin")
    monkeypatch.setattr(studio.subprocess, "run", lambda argv, **kw: calls.append(argv))
    state = studio.snapshot(root, None, False)
    options = state["alert_folders"]
    for p, kind, expected in (
        (d, "directory", d),
        (folder / "shortcut", "target", d),
        (folder / "bad file", "parent", folder),
        (broken, "parent", folder),
        (main, "parent", main.parent),
    ):
        option = options[str(p)]
        assert option["mode"] == kind
        assert do(root, "open-alert-folder", id=option["id"])["opened"]
        assert calls.pop() == ["/usr/bin/open", "-a", "Finder", str(expected)]
    issues = {i["path"]: i for i in state["catalog"]["issues"]}
    assert issues[str(broken)]["link"] == str(source / "gone")
    assert issues[str(main)]["link"] == "missing.md"
    assert issues[str(main)]["main_link"]
    assert main.is_symlink() and broken.is_symlink()
    assert not calls


def test_alert_folder_rejects_changed_or_arbitrary_destinations(lab, monkeypatch):
    root, project, source = lab
    d = project / ".agents/skills/old"
    d.mkdir(parents=True)
    other = d.with_name("other")
    other.mkdir()
    link = linked(project, ".agents", d, "alias")
    broken = linked(project, ".agents", d / "gone", "broken")
    old = studio.snapshot(root, None, False)["alert_folders"]
    original = {"id": old[str(d)]["id"]}
    calls = []
    monkeypatch.setattr(studio, "open_directory", lambda p: calls.append(p))
    for data in (
        {"path": str(source)},
        dict(original, path=str(source)),
        {"id": []},
        {"id": "unknown"},
        {"id": str(source)},
        {},
    ):
        with pytest.raises(ValueError):
            do(root, "open-alert-folder", **data)
    with pytest.raises(ValueError):
        studio.manage(root, "open-alert-folder", original, True)
    link.rename(link.with_name("saved"))
    link.symlink_to(other)
    broken.rename(broken.with_name("old-link"))
    broken.symlink_to("other-gone")
    for changed in (link, broken):
        with pytest.raises(ValueError):
            do(root, "open-alert-folder", id=old[str(changed)]["id"])
    (d / "SKILL.md").write_text("# Restored")
    with pytest.raises(ValueError):
        do(root, "open-alert-folder", **original)
    assert not calls
    assert str(d) not in studio.snapshot(root, None, False)["alert_folders"]
    d.rename(d.with_name("moved"))
    d.symlink_to(other)
    with pytest.raises(ValueError):
        do(root, "open-alert-folder", **original)
    assert not calls


def test_alert_folder_options_handle_unavailable_project_and_source(lab, monkeypatch):
    root, project, source = lab
    project.rename(project.with_name("moved project"))
    source.rename(source.with_name("moved source"))
    calls = []
    monkeypatch.setattr(studio, "open_directory", lambda p: calls.append(p))
    options = studio.snapshot(root, None, False)["alert_folders"]
    for path in [project, source]:
        option = options[str(path)]
        assert option["mode"] == "parent"
        do(root, "open-alert-folder", id=option["id"])
        assert calls.pop() == path.parent


def test_alert_open_main_link_inside_linked_skill(lab, monkeypatch):
    root, project, source = lab
    target = source.parent / "copy"
    target.mkdir()
    (target / "SKILL.md").symlink_to("missing.md")
    alias = linked(project, ".agents", target, "via")
    option = studio.snapshot(root, None, False)["alert_folders"][
        str(alias / "SKILL.md")
    ]
    assert option["mode"] == "parent"
    opened = []
    monkeypatch.setattr(studio, "open_directory", lambda p: opened.append(p))
    do(root, "open-alert-folder", id=option["id"])
    assert opened == [target]


def test_alert_open_does_not_follow_external_or_practice_target(lab, monkeypatch):
    root, project, _ = lab
    outside = root.parent.parent / "outside"
    outside.mkdir()
    alias = linked(project, ".agents", outside, "external")
    state = studio.snapshot(root, None, False)
    entry = next(row for row in state["catalog"]["issues"] if row["path"] == str(alias))
    assert entry["missing"] == "unknown"
    option = state["alert_folders"][str(alias)]
    assert option["mode"] == "parent"
    opened = []
    monkeypatch.setattr(studio, "open_directory", lambda p: opened.append(p))
    do(root, "open-alert-folder", id=option["id"])
    assert opened == [alias.parent]
    assert studio.snapshot(root, None, True)["alert_folders"] == {}


def test_check_reason_distinguishes_redirect_permission_and_non_directory(
    lab, monkeypatch
):
    root, project, source = lab
    redirect = project / ".claude/skills"
    redirect.parent.mkdir(parents=True, exist_ok=True)
    redirect.symlink_to(source.parent)
    denied = project / ".agents/skills"
    denied.mkdir(parents=True)
    wrong = project / ".gemini/skills"
    wrong.parent.mkdir(parents=True)
    wrong.write_text("test")
    original = Path.iterdir

    def iterdir(path):
        if path == denied:
            raise PermissionError
        return original(path)

    monkeypatch.setattr(Path, "iterdir", iterdir)
    state = studio.snapshot(root, None, False)
    assert state["projects"][0]["health"]["broken"] is None
    assert state["projects"][0]["has_problem"]
    data = state["catalog"]
    issues = {
        row["folder"]: row["reason"]
        for row in data["coverage"]
        if row["status"] == "unavailable"
    }
    assert issues[str(redirect)] == "redirected"
    assert issues[str(denied)] == "permission"
    assert issues[str(wrong)] == "not_directory"
    assert not any(
        e["path"].startswith(str(redirect))
        for skill in data["items"]
        for e in skill["entries"]
    )
    assert redirect.is_symlink() and wrong.read_text() == "test"


def test_inactive_project_tells_missing_from_wrong_type(lab):
    root, project, _ = lab
    project.rename(project.with_name("moved"))
    initial = (root / "state.yaml").read_bytes()
    assert (
        studio.snapshot(root, None, False)["inactive_projects"][0]["reason"]
        == "missing"
    )
    project.write_text("not a directory")
    assert (
        studio.snapshot(root, None, False)["inactive_projects"][0]["reason"]
        == "not_directory"
    )
    assert (root / "state.yaml").read_bytes() == initial
