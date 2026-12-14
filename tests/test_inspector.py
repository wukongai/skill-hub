import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from skillhub.inspector import inspect_skills, demo_report
from skillhub.inspector_http import handler_for


@pytest.fixture()
def lab(tmp_path):
    hub, home, project = (tmp_path / n for n in ("hub", "private-home", "client-x"))
    for folder in [
        hub / "adapters",
        hub / "profiles",
        home / "skills",
        project / "skills",
    ]:
        folder.mkdir(parents=True)
    for name in ("a", "b"):
        source = tmp_path / name
        source.mkdir()
        (source / "SKILL.md").write_text("# demo")
    (hub / "registry.yaml").write_text(
        f"skills:\n  k:\n    display_name: one\n    source: {tmp_path / 'a'}\n"
    )
    (hub / "adapters/x.yaml").write_text("name: x\nentrypoint: skills\n")
    (hub / "profiles/dev.yaml").write_text("name: dev\nenable: [k]\nadapters: [x]")
    (hub / "state.yaml").write_text(f"projects:\n  {project}:\n    profiles: [dev]\n")
    (home / "skills/one").symlink_to(tmp_path / "a")
    (project / "skills/one").symlink_to(tmp_path / "a")
    return hub, home, project


def scan(lab, **kwargs):
    hub, home, project = lab
    return inspect_skills(hub, project, home=home, **kwargs)


def test_real_identity_and_evidence(lab):
    r = scan(lab)
    assert len(r["assets"]) == 1 and len(r["entries"]) == 2
    assert [e["profiles"] for e in r["entries"]] == [[], ["dev"]]
    assert not r["issues"]
    assert r["assets"][0]["verified"] == "未验证"


def test_drift_and_conflict(lab):
    hub, home, project = lab
    (project / "skills/one").unlink()
    (project / "skills/one").symlink_to(project.parent / "b")
    (project / "skills/bad").symlink_to(project / "gone")
    (project / "skills/text").write_text("no")
    before = list(project.rglob("*"))
    r = scan(lab)
    assert len(r["assets"]) == 2
    assert {"同名异源", "断链", "身份待确认", "分配偏差"} <= {
        i["kind"] for i in r["issues"]
    }
    assert list(project.rglob("*")) == before
    assert not (hub / ".skillhub").exists()


def test_scope_and_failures(lab):
    with pytest.raises(ValueError):
        scan(lab, scopes=[])
    with pytest.raises(ValueError):
        scan(lab, adapters=["outside"])
    hub, home, project = lab
    (home / "skills").rename(home / "other")
    r = scan(lab)
    assert r["status"] == "partial" and len(r["entries"]) == 1
    assert scan(lab, scopes=["global"])["status"] == "failed"
    assert scan(lab, scopes=["project"])["status"] == "complete"
    with pytest.raises(InterruptedError):
        scan(lab, cancelled=lambda: True)


def test_plugins_and_demo(lab):
    hub, home, project = lab
    cache = home / ".claude/plugins/cache/vendor/tools/1/skills/one"
    cache.mkdir(parents=True)
    (cache / "SKILL.md").write_text("# plugin")
    (home / ".claude/settings.json").write_text(
        '{"enabledPlugins":{"tools@vendor":true}}'
    )
    (home / "skills/component").symlink_to(cache)
    r = scan(lab, plugins=True)
    assert len(r["assets"]) == 1 and r["plugins"][0]["enabled"] == "配置启用"
    assert any(i["kind"] == "跨通道同名" for i in r["issues"])
    assert demo_report()["mode"] == "demo"


def test_read_only_http(lab):
    hub, home, project = lab
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(hub, project, home=home))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        conn = HTTPConnection(*server.server_address, timeout=5)
        for path, code in [
            ("/", 200),
            ("/api/demo", 200),
            ("/api/options", 200),
            ("/api/apply", 404),
        ]:
            conn.request("GET", path)
            res = conn.getresponse()
            assert res.status == code
            res.read()
        for path, data, code in [
            ("/api/undo", {}, 404),
            ("/api/scan", {"scopes": ["global"], "adapters": ["x"]}, 200),
            ("/api/scan", {"project": "other"}, 400),
        ]:
            conn.request(
                "POST", path, json.dumps(data), {"Content-Type": "application/json"}
            )
            res = conn.getresponse()
            assert res.status == code
            if code == 200:
                assert len(json.load(res)["entries"]) == 1
            else:
                res.read()
    finally:
        server.shutdown()
        server.server_close()
        t.join()


def test_evidence_only_applies_to_matching_entry(lab):
    hub, home, project = lab
    receipts = hub / ".skillhub/observations.json"
    receipts.parent.mkdir()
    data = dict(
        path=str(home / "skills/one"),
        agent="x",
        source=str(hub.parent / "a"),
        level="recognized",
        observed_at="2025-01-01T00:00:00+00:00",
        expires_at="2099-01-01T00:00:00+00:00",
    )
    receipts.write_text(json.dumps([data]))
    first, second = scan(lab)["entries"]
    assert first["evidence"]["label"] == "宿主已识别"
    assert second["evidence"] is None
    data["expires_at"] = "2025-02-01T00:00:00+00:00"
    receipts.write_text(json.dumps([data]))
    assert scan(lab)["entries"][0]["evidence"]["label"] == "记录已过期"


def test_bad_profile_does_not_erase_other_results(lab):
    (lab[0] / "profiles/dev.yaml").write_text("enable: [{}]\nadapters: [x]")
    data = scan(lab)
    assert data["status"] == "partial" and len(data["entries"]) == 2
