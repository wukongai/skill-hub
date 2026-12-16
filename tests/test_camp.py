"""Students read the publisher's list and can study downloads without installing."""

import base64
import hashlib
import json
import shutil
import subprocess

import pytest
from skillhub import discovery, github, library, studio, versions
from skillhub.bootstrap import initialize
from test_learner import archive, client

TREE = "https://api.github.com/repos/wukongai/skill-hub/git/trees/HEAD?recursive=1"
CATALOG = "catalog/skills.json"
ITEM = dict(repo="wukongai/lessons", folder="skills/notes", description="会议纪要入门")


@pytest.fixture()
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "hub"
    initialize(root)
    return root


def camp(root, refresh=True, **extra):
    return studio.manage(root, "market-camp", dict(refresh=refresh, **extra), False)


def test_install_copy_explains_agent_directory_before_confirmation():
    discover = (studio.WEB / "discover.js").read_text()
    flow = (studio.WEB / "studio.js").read_text()
    assert "下载并安装到 Agent 目录" in discover
    assert "选择全局或项目目录，确认后才创建软链接。" in discover
    assert "选范围和 Agent 再确认" not in discover
    assert 'b.setAttribute("aria-describedby", help.id)' in discover
    assert "安装到哪里？" in flow
    assert "所选项目内的 Agent 技能目录" in flow
    assert "Agent 的全局技能目录" in flow
    assert "选择 Agent 并核对安装路径" in flow


def test_learner_interface_has_no_curator_or_legacy_apis(lab, monkeypatch):
    monkeypatch.setattr(
        discovery, "read_json", lambda *_: pytest.fail("unexpected network")
    )
    saved = lab / ".skillhub" / "skill-picks.yaml"
    saved.parent.mkdir(exist_ok=True)
    saved.write_text("private: existing\n")
    with client(studio.handler(lab)) as call:
        js = call("/discover.js") + call("/studio.js")
        for term in (
            "我的严选",
            "加入严选",
            "编辑严选",
            "选择严选清单文件",
            "保存快照并加入",
            "仅加入技能库",
            "加入并选择安装位置",
            "查看并安装",
            "查看 Skill",
        ):
            assert term not in js
        for term in (
            "训练营开源",
            "下载到技能库",
            "下载并安装到 Agent 目录",
            "查看与学习",
            "添加本地 Skill",
            "查看详情",
        ):
            assert term in js
        for op in ("save", "remove", "list", "open"):
            call("/api/market-" + op, {}, code=400)
        result = call("/api/market-camp", {"refresh": False})
        assert result["mode"] == "bundled" and {i["name"] for i in result["items"]} == {
            "skill-hub",
            "skill-engineering",
        }
        assert str(lab) not in json.dumps(result)
    assert saved.read_text() == "private: existing\n" and not (lab / "imports").exists()
    with pytest.raises(ValueError):
        camp(lab, url="https://invalid.example")
    with pytest.raises(ValueError):
        studio.manage(lab, "market-camp", {"refresh": True}, True)


def cloud(monkeypatch, items, damage=False):
    data = json.dumps({"format": "skill-hub-camp-v1", "items": items}).encode()
    sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def fetch(url):
        if url == TREE:
            return {
                "tree": [
                    {"type": "blob", "path": CATALOG, "sha": sha, "mode": "100644"}
                ]
            }
        assert url == "https://api.github.com/repos/wukongai/skill-hub/git/blobs/" + sha
        return {
            "encoding": "base64",
            "content": base64.b64encode(data + (b" " if damage else b"")).decode(),
        }

    monkeypatch.setattr(discovery, "read_json", fetch)


def test_publisher_can_change_or_empty_the_catalog(lab, monkeypatch):
    cloud(monkeypatch, [ITEM])
    result = camp(lab)
    assert result["mode"] == "cloud" and len(result["items"]) == 1
    row = result["items"][0]
    assert (
        row["name"] == "notes"
        and row["folder"] == "skills/notes"
        and row["description"] == ITEM["description"]
    )
    assert row["url"] == "https://github.com/wukongai/lessons"
    cloud(monkeypatch, [])
    assert camp(lab)["items"] == []
    cloud(monkeypatch, [ITEM], True)
    with pytest.raises(ValueError):
        camp(lab)


@pytest.mark.parametrize(
    "rows",
    [
        [ITEM, ITEM],
        [dict(ITEM, repo="another/lessons")],
        [dict(ITEM, folder="../other")],
        [dict(ITEM, folder="skills/..")],
        [dict(ITEM, url="file:///local")],
        [dict(ITEM, description="")],
        [ITEM] * 81,
    ],
)
def test_bad_publisher_catalog_does_not_silently_add_entries(lab, monkeypatch, rows):
    cloud(monkeypatch, rows)
    with pytest.raises(ValueError):
        camp(lab)


def test_verify_only_named_repos_before_catalog_publication(lab, monkeypatch):
    def tree(url):
        assert url in {TREE, TREE.replace("skill-hub", "skill-engineering")}
        return {
            "tree": [
                {
                    "path": "skills/skill-engineering/SKILL.md",
                    "type": "blob",
                    "mode": "100644",
                },
                {"path": "skills/unlisted/SKILL.md", "type": "blob", "mode": "100644"},
            ]
        }

    monkeypatch.setattr(discovery, "read_json", tree)
    result = camp(lab)
    assert result["mode"] == "verified" and [x["name"] for x in result["items"]] == [
        "skill-engineering"
    ]
    monkeypatch.setattr(
        discovery, "read_json", lambda _: {"tree": [], "truncated": True}
    )
    with pytest.raises(ValueError):
        camp(lab)


def test_download_and_read_offline_does_not_install(lab, monkeypatch):
    doc = "# 学习\n<img src='https://invalid.example/a.png'>\n"
    data = archive(
        {
            "lessons-main/skills/notes/SKILL.md": doc,
            "lessons-main/other/SKILL.md": "wrong",
        }
    )
    cloud(monkeypatch, [ITEM])
    row = camp(lab)["items"][0]
    monkeypatch.setattr(github, "download", lambda repo: data)
    ref = {"url": row["url"], "folder": row["folder"]}
    preview = studio.manage(lab, "market-preview", ref, False)
    assert preview["markdown"] == doc
    assert not (lab / "imports").exists()
    studio.manage(lab, "market-import", dict(ref, digest=preview["digest"]), False)
    monkeypatch.setattr(github, "download", lambda *_: pytest.fail("offline"))
    item = studio.snapshot(lab, None, False)["catalog"]["items"][0]
    assert not item["entries"]
    assert studio.manage(lab, "read-skill", {"item": item["id"]}, False) == {
        "markdown": doc
    }
    assert not studio.snapshot(lab, None, False)["records"]


def test_read_only_an_identified_local_regular_file(lab):
    source = lab.parent / "test-reader"
    source.mkdir()
    doc = source / "SKILL.md"
    doc.write_text("demo")
    library.register(lab, source, "reader")
    item = studio.snapshot(lab, None, False)["catalog"]["items"][0]
    for body in [
        {"item": "not-found"},
        {"path": str(doc)},
        {"item": item["id"], "path": str(doc)},
    ]:
        with pytest.raises(ValueError):
            studio.manage(lab, "read-skill", body, False)
    doc.write_text("a" * (versions.LIMIT + 1))
    with pytest.raises(ValueError):
        studio.manage(lab, "read-skill", {"item": item["id"]}, False)
    doc.rename(source / "other")
    doc.symlink_to(source / "other")
    with pytest.raises(ValueError):
        studio.manage(lab, "read-skill", {"item": item["id"]}, False)


PICK = dict(
    section="curated",
    url="https://github.com/maker/note",
    folder=".",
    author="原作者",
    description="整理笔记",
    reason="适合初次练习",
)
WORK = dict(
    section="community",
    url="https://github.com/learner/demo",
    folder="skills/notes",
    author="同学甲",
    description="将课堂记录整理成提纲",
)


def collections(monkeypatch, rows, official=None, damage=False):
    blobs, entries = {}, []
    for name, fmt, items in [
        ("skills", "skill-hub-camp-v1", official if official is not None else [ITEM]),
        ("showcase", "skill-hub-showcase-v1", rows),
    ]:
        raw = json.dumps(dict(format=fmt, items=items)).encode()
        sha = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
        entries.append(
            dict(type="blob", path=f"catalog/{name}.json", sha=sha, mode="100644")
        )
        payload = raw + (b" " if damage and name == "showcase" else b"")
        blobs[sha] = dict(encoding="base64", content=base64.b64encode(payload).decode())

    def fetch(url):
        if url == TREE:
            return {"tree": entries}
        assert url.startswith(
            "https://api.github.com/repos/wukongai/skill-hub/git/blobs/"
        )
        return blobs[url.split("/")[-1]]

    monkeypatch.setattr(discovery, "read_json", fetch)


def test_showcase_channels_and_compatible_directory(lab, monkeypatch):
    assert not camp(lab, False)["showcase"]
    cloud(monkeypatch, [ITEM])
    old = camp(lab)
    assert old["items"][0]["name"] == "notes" and not old["showcase"]
    collections(
        monkeypatch, [PICK, WORK, dict(WORK, folder="other", reason="进阶练习")]
    )
    new = camp(lab)
    assert old["items"] == new["items"]
    pick, work, both = new["showcase"]
    assert pick["reason"] == PICK["reason"] and pick["origin"] == "maker/note"
    assert work["author"] == WORK["author"] and not work.get("reason")
    assert both["section"] == "community" and both["reason"] == "进阶练习"
    assert not (lab / "imports").exists()
    collections(monkeypatch, [])
    assert not camp(lab)["showcase"]
    collections(monkeypatch, [WORK], damage=True)
    with pytest.raises(ValueError):
        camp(lab)


@pytest.mark.parametrize(
    "rows",
    [
        [dict(PICK, reason=" ")],
        [dict(PICK, author="")],
        [dict(WORK, section="camp")],
        [dict(WORK, url="https://example.org/skill")],
        [dict(WORK, folder="../bad")],
        [dict(WORK, url="https://github.com/name/repo?token=private")],
        [dict(WORK, url="https://github.com/learner/demo/tree/main/skills/wrong")],
        [dict(WORK, author="a\nb")],
        [dict(WORK, author="a" * 65)],
        [dict(WORK, writer=True)],
        [dict(WORK, reason=3)],
        [
            WORK,
            dict(
                WORK,
                url="https://github.com/LEARNER/demo",
                section="curated",
                reason="ok",
            ),
        ],
        [dict(WORK, url="https://github.com/wukongai/lessons")],
        [dict(WORK, description="")],
        [WORK] * 81,
    ],
)
def test_bad_showcase_is_rejected(lab, monkeypatch, rows):
    collections(monkeypatch, rows)
    with pytest.raises(ValueError):
        camp(lab)


def test_showcase_validated_submission_stays_local(lab, monkeypatch):
    monkeypatch.setattr(discovery, "read_json", lambda *_: pytest.fail("no network"))
    data = {k: v for k, v in WORK.items() if k != "section"}
    data["url"] = "learner/demo"
    original = (lab / "registry.yaml").read_bytes()
    with client(studio.handler(lab)) as request:
        result = request("/api/market-draft", data)
        assert result["draft"] == {"format": "skill-hub-submission-v1", "item": WORK}
        from_link = request(
            "/api/market-draft",
            dict(data, url=WORK["url"] + "/tree/main/skills/notes", folder=""),
        )
        assert from_link["draft"] == result["draft"]
        for extras in (
            dict(reason="I recommend"),
            dict(section="curated"),
            dict(url="file:///tmp/notes"),
            dict(folder="/tmp/notes"),
            dict(folder="a/.."),
            dict(author=""),
            dict(url="https://github.com/foo/project?x=1"),
        ):
            request("/api/market-draft", {**data, **extras}, code=400)
        for op in ("publish", "save", "recommend"):
            request("/api/market-" + op, data, code=400)
        js = request("/discover.js")
        for label in ("训练营开源", "腾讯 SkillHub", "skills.sh", "GitHub"):
            assert label in js
        assert "悟空开源" not in js and "加入严选" not in js
    assert (
        original == (lab / "registry.yaml").read_bytes()
        and not (lab / "imports").exists()
    )
    with pytest.raises(ValueError):
        studio.manage(lab, "market-draft", data, True)


def test_showcase_third_party_preview_and_pinned_download(lab, monkeypatch):
    collections(monkeypatch, [dict(WORK, reason="推荐学习")])
    row = camp(lab)["showcase"][0]
    raw = archive(
        {
            "repo-main/skills/notes/SKILL.md": "# Class",
            "repo-main/other/SKILL.md": "# Other",
        }
    )
    monkeypatch.setattr(
        github,
        "download",
        lambda repo: raw if repo == "learner/demo" else pytest.fail(repo),
    )
    ref = dict(url=row["url"], folder=row["folder"])
    result = studio.manage(lab, "market-preview", ref, False)
    assert result["markdown"] == "# Class"
    assert not (lab / "imports").exists()
    with pytest.raises(ValueError):
        studio.manage(lab, "market-import", dict(ref, digest="bad"), False)
    studio.manage(lab, "market-import", dict(ref, digest=result["digest"]), False)
    assert studio.manage(lab, "market-preview", ref, False)["existing"] == "notes"
    assert not studio.snapshot(lab, None, False)["records"]


def test_showcase_supported_public_sources(lab, monkeypatch):
    collections(
        monkeypatch,
        [
            dict(PICK, url="https://skills.sh/team/repo/notes", folder="skills/notes"),
            dict(PICK, url="https://skillhub.cn/skills/team/notes"),
        ],
    )
    rows = camp(lab)["showcase"]
    assert [r["provider"] for r in rows] == ["skills", "tencent"]
    collections(
        monkeypatch,
        [
            WORK,
            dict(
                PICK, url="https://skills.sh/learner/demo/notes", folder="skills/notes"
            ),
        ],
    )
    with pytest.raises(ValueError):
        camp(lab)


def test_finder_exposes_only_current_catalogs():
    if not shutil.which("node"):
        pytest.skip("Node.js required for the discovery UI")
    script = (studio.WEB / "discover.js").read_text()
    config = script[: script.index("const samples =")]
    labels = 'console.log(JSON.stringify(Object.values(catalogs).map(c => c.title)));'
    output = subprocess.check_output(["node", "-"], input=config + labels, text=True)
    assert json.loads(output) == ["训练营开源", "腾讯 SkillHub", "skills.sh", "GitHub"]
