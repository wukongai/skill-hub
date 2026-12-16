"""Public discovery and explicit single-skill installation."""

import json
import stat
import zipfile
from pathlib import Path

import pytest
from test_learner import archive, client
from skillhub import github, studio
from skillhub.bootstrap import initialize

GH = "https://github.com/team/toolbox"
SH = "https://skills.sh/team/toolbox/notes"
CN = "https://skillhub.cn/skills/notes"
META = "---\nname: notes\nversion: 1.2\n---\n# 会议纪要\n"
GIT = archive(
    {
        "pkg-main/skills/notes/SKILL.md": META,
        "pkg-main/skills/notes/run.sh": "exit 9",
        "pkg-main/other/SKILL.md": "# Other",
    }
)
ZIP = archive({"SKILL.md": META, "docs/read.md": "内容"})


@pytest.fixture
def lab(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    root = home / ".skillhub"
    initialize(root)
    work = home / "workspace"
    work.mkdir()
    return root, work


def call(root, route, **data):
    return studio.manage(root, "market-" + route, data, False)


def test_entry_points_and_practice(lab):
    root, _ = lab
    js = (studio.WEB / "studio.js").read_text()
    assert "#discover" in (studio.WEB / "studio.html").read_text() and "找 Skill" in js
    for route in [
        "market-search",
        "market-import",
        "market-camp",
        "market-list",
        "market-save",
        "market-open",
        "market-remove",
        "market-preview",
        "github-preview",
        "github-import",
    ]:
        with pytest.raises(ValueError, match="练习"):
            studio.manage(root, route, {}, True)


def test_routing_and_encoded_queries(lab, monkeypatch):
    from skillhub import discovery as d

    root, _ = lab
    seen = []

    def api(url):
        seen.append(url)
        if "api.github.com" in url:
            return {
                "items": [
                    {
                        "full_name": "team/toolbox",
                        "description": "test",
                        "html_url": "https://invalid.example",
                    }
                ]
            }
        if "skills.sh" in url:
            return {
                "skills": [
                    {"name": "notes", "source": "team/toolbox", "skillId": "notes"},
                    {"source": "../../../outside", "skillId": "junk"},
                ]
            }
        return {
            "code": 0,
            "data": {
                "skills": [
                    {
                        "slug": "notes",
                        "name": "纪要",
                        "description_zh": '{"answer":"开会"}',
                        "homepage": "bad",
                    }
                ]
            },
        }

    monkeypatch.setattr(d, "read_json", api)
    for provider, url in [("github", GH), ("skills", SH), ("tencent", CN)]:
        row = call(root, "search", provider=provider, query="纪要&pdf")["items"][0]
        assert row["url"] == url and "%26pdf" in seen[-1]
        if provider == "tencent":
            assert row["description"] == "开会"
    for query, url in [(SH, SH), (GH, GH), ("team/toolbox", GH), (CN, CN)]:
        assert (
            call(root, "search", provider="skills", query=query)["items"][0]["url"]
            == url
        )
    assert len(seen) == 3


@pytest.mark.parametrize(
    "bad",
    [
        "http://github.com/team/toolbox",
        "https://skills.sh.evil.test/team/toolbox/notes",
        "https://skillhub.cn@bad.test/skills/a",
        "https://skillhub.cn/skills/../out",
        "file:///tmp/test",
        "/tmp/notes",
        "https://localhost:80/path",
        "https://skillhub.cn/skills/n?token=x",
    ],
)
def test_reject_non_market_urls(lab, bad, monkeypatch):
    from skillhub import discovery as d

    monkeypatch.setattr(d, "read_json", lambda u: pytest.fail("unexpected network"))
    with pytest.raises(ValueError):
        call(lab[0], "search", query=bad, provider="tencent")
    with pytest.raises(ValueError):
        call(lab[0], "preview", url=bad)


def test_redirect_allowlist():
    from skillhub.discovery import valid_cdn

    assert valid_cdn(
        "https://skillhub-1388575217.cos.accelerate.myqcloud.com/object?x=1"
    )
    for bad in [
        "https://other.myqcloud.com/file",
        "http://skillhub-1388575217.cos.accelerate.myqcloud.com/file",
        "https://skillhub-1388575217.cos.accelerate.myqcloud.com@evil.test/a",
        "https://127.0.0.1/x",
    ]:
        assert not valid_cdn(bad)


def test_repo_choices_and_pinned_import(lab, monkeypatch):
    root, work = lab
    monkeypatch.setattr(github, "download", lambda repo: GIT)
    before = (root / "registry.yaml").read_bytes()
    choice = call(root, "preview", url=GH)
    assert set(choice["folders"]) == {"other", "skills/notes"}
    detail = call(root, "preview", url=SH)
    assert (
        detail["folder"] == "skills/notes"
        and "run.sh" in detail["files"]
        and "会议" in detail["markdown"]
    )
    assert (
        not (root / "imports").exists()
        and before == (root / "registry.yaml").read_bytes()
    )
    with pytest.raises(ValueError):
        call(root, "import", url=SH, folder="other", digest=detail["digest"])
    args = dict(url=SH, folder=detail["folder"], digest=detail["digest"])
    monkeypatch.setattr(
        github,
        "download",
        lambda repo: archive({"repo/skills/notes/SKILL.md": "changed"}),
    )
    with pytest.raises(ValueError, match="变化"):
        call(root, "import", **args)
    monkeypatch.setattr(github, "download", lambda repo: GIT)
    item = call(root, "import", **args)["item"]
    assert (
        item["key"] == "notes"
        and (Path(item["source"]) / "run.sh").read_text() == "exit 9"
    )
    assert not list(work.iterdir())
    row = studio.snapshot(root, None, False)["catalog"]["items"][0]
    assert (
        row["origin"] == "github"
        and row["listing"] == SH
        and row["repository"] == "team/toolbox"
    )
    assert call(root, "preview", url=SH)["existing"] == "notes"
    with pytest.raises(ValueError):
        call(root, "import", **args)
    assert len(list((root / "imports").iterdir())) == 1


def test_cn_bare_and_wrapped_archive_http(lab, monkeypatch):
    from skillhub import discovery as d

    root, work = lab
    monkeypatch.setattr(d, "cn_download", lambda slug: ZIP)
    with client(studio.handler(root)) as request:
        assert "找 Skill" in request("/discover.js")
        detail = request("/api/market-preview", dict(url=CN))
        args = dict(url=CN, folder=detail["folder"], digest=detail["digest"])
        request("/api/market-import", args, origin="https://evil.test", code=403)
        item = request("/api/market-import", args)["item"]
        row = request("/api/state")["catalog"]["items"][0]
        assert row["origin"] == "tencent" and row["listing"] == CN
        assert (Path(item["source"]) / "docs/read.md").read_text() == "内容"
        assert not list(work.iterdir()) and not row["entries"]
        assert row["version"]["value"] == "1.2"
    monkeypatch.setattr(
        d, "cn_download", lambda slug: archive({"package/SKILL.md": META})
    )
    assert call(root, "preview", url=CN)["folder"] == "."


def test_cn_invalid_archives(lab, monkeypatch):
    from skillhub import discovery as d

    link = zipfile.ZipInfo("bad")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    for payload in [
        archive({"SKILL.md": META, "../escape": "x"}),
        archive({"SKILL.md": META, link: "destination"}),
        archive({"SKILL.md": META, ".env": "x"}),
        b"invalid",
    ]:
        monkeypatch.setattr(d, "cn_download", lambda slug: payload)
        with pytest.raises(ValueError):
            call(lab[0], "preview", url=CN)


def test_wrong_digest_rejected_before_download_is_saved(lab, monkeypatch):
    from skillhub import discovery as d

    root, work = lab
    monkeypatch.setattr(d, "cn_download", lambda slug: ZIP)
    for op in ("preview", "import"):
        with pytest.raises(ValueError):
            call(root, op, url=CN, digest="a" * 64, folder=".")
    assert not list(work.iterdir()) and not (root / "imports").exists()


def test_github_default_branch_and_folder(lab, monkeypatch):
    from skillhub import discovery as d

    root, _ = lab
    monkeypatch.setattr(d, "read_json", lambda url: {"default_branch": "main"})
    monkeypatch.setattr(github, "download", lambda repo: GIT)
    result = call(root, "preview", url=GH + "/tree/main/skills/notes")
    assert result["folder"] == "skills/notes"
    for url in [
        GH + "/tree/master/skills/notes",
        SH + "-missing",
        GH + "/tree/main/wrong",
    ]:
        with pytest.raises(ValueError):
            call(root, "preview", url=url)


def test_cn_source_has_correct_record(lab, monkeypatch):
    from skillhub import discovery as d, versions

    root, _ = lab
    monkeypatch.setattr(d, "cn_download", lambda slug: ZIP)
    detail = call(root, "preview", url=CN)
    call(root, "import", url=CN, folder=detail["folder"], digest=detail["digest"])
    row = studio.snapshot(root, None, False)["catalog"]["items"][0]
    assert versions.upstream(row)["digest"] == row["version"]["digest"]
    js = (studio.WEB / "studio.js").read_text()
    assert 'if (s.repository && s.origin === "github")' in js
    assert 'if (s.origin === "tencent")' in js


def test_cn_namespace_keeps_each_publisher(lab, monkeypatch):
    from skillhub import discovery as d, versions

    root, _ = lab

    def listing(who):
        return dict(
            name="纪要",
            slug="notes",
            version="1.2.0",
            namespace={
                "handle": who,
                "canonicalName": "@" + who + "/notes",
                "publicSlug": "notes",
            },
        )

    monkeypatch.setattr(
        d,
        "read_json",
        lambda u: {
            "code": 0,
            "data": {"skills": [listing("alice"), listing("bob"), listing("carol")]},
        },
    )
    rows = call(root, "search", query="纪要", provider="tencent")["items"]
    assert len(rows) == 3
    assert rows[1]["origin"] == "@bob/notes"
    url = "https://skillhub.cn/skills/bob/notes"
    assert rows[1]["url"] == url
    assert (
        d.source("@bob/notes")[0]
        == d.source("https://www.skillhub.cn/skills/bob/notes")[0]
        == url
    )
    refs = []

    def load(x):
        refs.append(x)
        return archive(
            {
                "SKILL.md": META,
                "_meta.json": json.dumps(dict(slug="notes", version="1.2.0")),
            }
        )

    monkeypatch.setattr(d, "cn_download", load)
    detail = call(root, "preview", url=url, expected="1.2.0")
    assert detail["name"] == "notes" and detail["published"] == "1.2.0"
    call(root, "import", url=url, digest=detail["digest"], folder=".")
    row = studio.snapshot(root, None, False)["catalog"]["items"][0]
    assert row["origin"] == "tencent" and row["listing"] == url
    assert versions.upstream(row)["value"] == "1.2"
    assert refs == ["@bob/notes"] * 3


def test_cn_mismatch_cannot_be_saved(lab, monkeypatch):
    from skillhub import discovery as d

    root, _ = lab
    for slug, version in [("notes", "1.0.0"), ("other", "2.0.0")]:
        raw = archive(
            {
                "SKILL.md": META,
                "_meta.json": json.dumps(dict(slug=slug, version=version)),
            }
        )
        monkeypatch.setattr(d, "cn_download", lambda ref: raw)
        with pytest.raises(ValueError, match="不一致"):
            call(
                root,
                "preview",
                url="https://skillhub.cn/skills/org/notes",
                expected="2.0.0",
            )
    assert not (root / "imports").exists()


def test_cn_rejects_inconsistent_identity(lab, monkeypatch):
    from skillhub import discovery as d

    rows = [
        dict(
            name="A",
            slug="notes",
            namespace={"handle": "someone", "canonicalName": "@other/notes"},
        )
    ]
    monkeypatch.setattr(
        d, "read_json", lambda url: {"code": 0, "data": {"skills": rows}}
    )
    assert call(lab[0], "search", query="纪要", provider="tencent")["items"] == []
