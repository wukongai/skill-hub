"""Teaching view. Simulated student files only."""

import os
import sys

import pytest

from skillhub import studio, library
from skillhub.bootstrap import initialize


MAIN = """---
name: notes
description: 把速记转为有责任人的待办。
---

## 工作流程
1. 提取行动项，参考 [格式](references/格式.md)。
2. 调用 `scripts/build.py` 生成待办。
## 功能
- 提取负责人
- 归档结果
## 校验
参见 `tests/example.md`。
"""


@pytest.fixture
def sample(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for var in ["SKILLHUB_HOME", "SKILLHUB_ENGINEERING_CLI"]:
        monkeypatch.delenv(var, raising=False)
    root = home / ".skillhub"
    initialize(root)
    folder = home / "source" / "notes"
    for name, text in {
        "SKILL.md": MAIN,
        "skill.contract.yaml": "inputs: [会议记录]\noutputs: [行动清单]\n",
        "scripts/build.py": '"""按负责人分组。"""\nraise RuntimeError()',
        "templates/result.md": "# 待办表格",
        "references/格式.md": "<script>alert(1)</script>",
        "tests/example.md": "应有负责人",
    }.items():
        f = folder / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    library.register(root, folder, "notes")
    item = studio.snapshot(root, None, False)["catalog"]["items"][0]
    return root, folder, item["id"]


def call(sample, route, **data):
    root, _, item = sample
    return studio.manage(root, route, {"item": item, **data}, False)


def test_folder_and_script_are_text_only(sample):
    root, folder, _ = sample
    original = {f.name: f.read_bytes() for f in root.glob("*.yaml")}
    view = call(sample, "read-skill", folder=True)
    assert view["markdown"] == MAIN
    assert {x["path"] for x in view["files"]} >= {
        "SKILL.md",
        "scripts",
        "references/格式.md",
    }
    for path in ["scripts/build.py", "references/格式.md", "templates/result.md"]:
        assert (
            call(sample, "read-skill-file", path=path)["text"]
            == (folder / path).read_text()
        )
    assert {f.name: f.read_bytes() for f in root.glob("*.yaml")} == original


@pytest.mark.parametrize(
    "path",
    [
        "",
        "../notes/SKILL.md",
        "/SKILL.md",
        "./SKILL.md",
        "scripts//build.py",
        r"scripts\build.py",
        ".git/config",
        None,
        ["SKILL.md"],
    ],
)
def test_reject_invalid_file_names(sample, path):
    with pytest.raises(ValueError):
        call(sample, "read-skill-file", path=path)


def test_hidden_large_binary_and_link_targets_never_open(sample):
    root, folder, _ = sample
    outside = root / "external"
    outside.mkdir()
    (outside / "outside.md").write_text("external content")
    (folder / "link").symlink_to(outside)
    (folder / "alias.md").symlink_to(outside / "outside.md")
    os.link(outside / "outside.md", folder / "hard.md")
    for name, body in [
        (".env.local", b"hidden"),
        ("credentials.json", b"hidden"),
        ("binary.txt", b"a\x00b"),
        ("large.md", b"x" * 524289),
    ]:
        (folder / name).write_bytes(body)
    files = call(sample, "read-skill", folder=True)["files"]
    assert not any(x["path"].endswith("outside.md") for x in files)
    for name in (
        "alias.md",
        "link/outside.md",
        "hard.md",
        ".env.local",
        "credentials.json",
        "binary.txt",
        "large.md",
    ):
        with pytest.raises(ValueError):
            call(sample, "read-skill-file", path=name)
    (folder / "scripts").rename(folder / "old")
    (folder / "scripts").symlink_to(outside)
    with pytest.raises(ValueError):
        call(sample, "read-skill-file", path="scripts/outside.md")


def test_lesson_has_source_lines_and_edit_targets(sample):
    lesson = call(sample, "study-case")
    assert "责任人" in lesson["purpose"]["text"] and lesson["purpose"]["line"] == 3
    assert [x["line"] for x in lesson["steps"]] == [7, 8]
    assert lesson["steps"][1]["links"] == ["scripts/build.py"]
    assert "提取负责人" in str(lesson["features"])
    assert "行动清单" in str(lesson["facts"])
    assert {x["path"] for x in lesson["edits"]} >= {
        "SKILL.md",
        "templates/result.md",
        "scripts/build.py",
    }
    assert lesson["engineering"]["status"] == "missing"
    assert all(x["verify"] for x in lesson["edits"])


def test_unknown_case_has_no_invented_workflow_and_no_execution(sample):
    _, folder, _ = sample
    (folder / "SKILL.md").write_text("# 说明\n仅供查看。\n```\n1. 不要当作流程\n```")
    lesson = call(sample, "study-case")
    assert not lesson["steps"] and "仅供查看" in str(lesson["purpose"])
    for data in (
        {"path": "SKILL.md"},
        {"source": str(folder)},
        {"command": "anything"},
    ):
        with pytest.raises(ValueError):
            call(sample, "study-case", **data)


def test_engineering_uses_trusted_tool_with_only_required_files(sample, monkeypatch):
    _, folder, _ = sample
    tool = folder.parent / "trusted"
    tool.write_text(
        f"#!{sys.executable}\n"
        + """import sys, pathlib, json
assert sys.argv[1] == "lint" and "--json" in sys.argv
root = pathlib.Path(sys.argv[2])
assert root.joinpath("SKILL.md").exists() and not root.joinpath("scripts").exists()
print(json.dumps({"errors": 0, "warnings": 1, "issues": [{"rule_id":"SKILL019","line":3,
"path":str(root/"SKILL.md"),"message":"Check trigger","hint":"Shorten it"}]}))
"""
    )
    tool.chmod(0o700)
    monkeypatch.setenv("SKILLHUB_ENGINEERING_CLI", str(tool))
    result = call(sample, "study-case")["engineering"]
    assert result["status"] == "checked" and result["issues"][0]["line"] == 3
    monkeypatch.setenv("SKILLHUB_ENGINEERING_CLI", str(folder / "scripts/build.py"))
    assert call(sample, "study-case")["engineering"]["status"] != "checked"


def test_reader_requires_scanned_id_and_practice_boundary(sample, monkeypatch):
    root, folder, item = sample
    for route, extra in [
        ("study-case", {}),
        ("read-skill", {"folder": True}),
        ("read-skill-file", {"path": "SKILL.md"}),
    ]:
        with pytest.raises(ValueError):
            studio.manage(root, route, {"item": "other", **extra}, False)
        with pytest.raises(ValueError):
            studio.manage(
                root, route, {"item": item, **extra, "source": str(folder)}, False
            )
    monkeypatch.setattr(
        studio,
        "snapshot",
        lambda *a: {
            "catalog": {
                "items": [
                    {"id": item, "source": str(root.parent.parent), "available": True}
                ]
            }
        },
    )
    with pytest.raises(ValueError):
        studio.manage(root, "study-case", {"item": item}, True)


def test_code_explanation_links_declarations_without_importing(sample):
    _, folder, _ = sample
    (folder / "scripts/build.py").write_text(
        'raise RuntimeError("should never run")\n'
        'def by_owner(items):\n    """按负责人拆开行动项。"""\n    return {}\n'
    )
    lesson = call(sample, "study-case")
    point = lesson["functions"][0]
    assert point["path"] == "scripts/build.py" and point["line"] == 2
    assert "by_owner" in point["name"] and "负责人" in point["text"]
    assert (
        "负责人" in lesson["edits"][1]["text"]
        or "提取行动项" in lesson["edits"][1]["text"]
    )


def test_steps_do_not_include_test_cases_or_numbered_constraints(sample):
    _, folder, _ = sample
    (folder / "SKILL.md").write_text(
        "# 说明\n## 流程\n1. 分组\n2. 核对\n## 测试\n1. 不应被列入\n## 规则\n1. 不能当作流程\n"
    )
    lesson = call(sample, "study-case")
    assert [s["text"] for s in lesson["steps"]] == ["分组", "核对"]


def test_missing_tool_and_truncated_tree_are_explicit(sample, monkeypatch):
    from skillhub import study

    _, folder, _ = sample
    monkeypatch.setenv("SKILLHUB_ENGINEERING_CLI", str(folder.parent / "not-installed"))
    assert call(sample, "study-case")["engineering"]["status"] == "unavailable"
    monkeypatch.setattr(study, "MAX_ENTRIES", 3)
    assert call(sample, "read-skill", folder=True)["truncated"]
    assert call(sample, "read-skill", folder=True)["markdown"] == MAIN


def test_oversized_main_still_lets_students_open_other_files(sample):
    _, folder, _ = sample
    (folder / "SKILL.md").write_text("x" * 524289)
    view = call(sample, "read-skill", folder=True)
    assert "512" in view["unavailable"]
    assert (
        call(sample, "read-skill-file", path="templates/result.md")["text"]
        == "# 待办表格"
    )
    with pytest.raises(ValueError):
        call(sample, "study-case")


def test_details_are_bound_to_selected_source_even_for_same_name(sample):
    root, first, current = sample
    other = root.parent / ".claude/skills/notes"
    other.mkdir(parents=True)
    long = "会议纪要。" * 41 + "不适用于财务预测。"
    (other / "SKILL.md").write_text(
        f"---\nname: notes\ndescription: {long}\n---\n## 流程\n1. 归纳\n"
    )
    items = studio.snapshot(root, None, False)["catalog"]["items"]
    selected = next(i for i in items if i["source"] == str(other))
    assert selected["name"] == "notes" and selected["id"] != current
    a = call(sample, "study-case")
    b = call((root, other, selected["id"]), "study-case")
    assert (a["source"], b["source"]) == (str(first), str(other))
    assert b["purpose"]["text"] == long and a["steps"][0]["line"] == 7
    assert b["steps"][0]["line"] == 6 and b["digest"] != a["digest"]
    assert any("scripts/build.py" in str(x) for x in a["lessons"])
    assert "scripts/build.py" not in str(b["lessons"])


def audit(sample, **params):
    return call(sample, "study-audit", **params)


def test_study_audit_rejects_mismatches_and_does_not_claim_results(sample, monkeypatch):
    root, folder, item = sample
    digest = call(sample, "study-case")["digest"]
    assert audit(sample, digest=digest) == {"status": "missing"}
    for details in ({"path": str(folder)}, {"command": "audit"}, {}):
        with pytest.raises(ValueError):
            audit(sample, **details)
    with pytest.raises(ValueError):
        studio.manage(root, "study-audit", {"item": item, "digest": digest}, True)
    (folder / "SKILL.md").write_text("new")
    with pytest.raises(ValueError, match="变化"):
        audit(sample, digest=digest)


def test_study_audit_isolated_advice_and_coverage(sample, monkeypatch):
    _, folder, _ = sample
    digest = call(sample, "study-case")["digest"]
    (folder / ".env.local").write_text("hidden")
    (folder / "copy").symlink_to(folder / "scripts")
    (folder / "icon.png").write_bytes(b"\x00\x01")
    binary = folder.parent / "trusted-audit"
    binary.write_text(
        f"#!{sys.executable}\n"
        + """import json,sys,pathlib
root=pathlib.Path(sys.argv[2])
assert sys.argv[1]=='audit' and '--json' in sys.argv
assert not (root/'.env.local').exists() and not (root/'icon.png').exists()
assert not (root/'copy').exists() and (root/'scripts/build.py').is_file()
print(json.dumps(dict(target=str(root),profile='personal',failures=1,warnings=0,
score=dict(total=74,grade='C',dimensions=[dict(label='稳定性',score=64,findings=['缺测试'])]),
assessment=dict(skill_type='atomic',coverage_percent=72),
security=dict(status='blocked',scanned_files=4,links=[dict(host='example.org',path='SKILL.md',line=2,kind='reference')]),
issues=[dict(rule_id='FAIL1',layer='security',level='FAIL',path=str(root/'scripts/build.py'),
message='check',line=2,hint='test suggestion')])) )
sys.exit(1)
"""
    )
    binary.chmod(0o700)
    monkeypatch.setenv("SKILLHUB_ENGINEERING_CLI", str(binary))
    result = audit(sample, digest=digest)
    assert (
        result["status"] == "checked"
        and result["partial"]
        and result["source"] == str(folder)
    )
    assert result["security"] == "blocked" and result["domains"] == ["example.org"]
    assert result["failures"] == 1 and result["score"] == 74
    issue = result["issues"][0]
    assert issue["path"] == "scripts/build.py" and issue["line"] == 2
    assert issue["tip"] == "test suggestion" and issue["verify"]
    assert (folder / "scripts/build.py").read_text().endswith("raise RuntimeError()")


def test_study_audit_does_not_show_a_success_for_incomplete_output(sample, monkeypatch):
    _, folder, _ = sample
    digest = call(sample, "study-case")["digest"]
    binary = folder.parent / "invalid"
    binary.write_text(f"#!{sys.executable}\nprint('{{}}')\n")
    binary.chmod(0o700)
    monkeypatch.setenv("SKILLHUB_ENGINEERING_CLI", str(binary))
    assert audit(sample, digest=digest)["status"] == "unavailable"
    monkeypatch.setenv("SKILLHUB_ENGINEERING_CLI", str(folder / "scripts/build.py"))
    assert audit(sample, digest=digest)["status"] == "unavailable"


def test_learning_links_declared_scope_and_input_output_to_the_selected_contract(
    sample,
):
    _, folder, _ = sample
    (folder / "skill.contract.yaml").write_text(
        "triggers:\n  use_when: [汇总负责人、截止日, 记录待办]\n  do_not_use_when: [临时翻译]\n"
        "inputs:\n  - name: meeting_notes\noutputs: [{name: todo_list}]\n"
    )
    lesson = call(sample, "study-case")
    facts = {e["label"]: e for e in lesson["facts"]}
    assert facts["输入"]["text"] == "meeting_notes"
    assert facts["输出"]["text"] == "todo_list"
    assert facts["不适用"]["text"] == "临时翻译"
    assert facts["何时使用"]["line"] == 2
    notes = str(lesson["lessons"])
    assert "汇总负责人、截止日" in notes and "临时翻译" in notes
    assert "meeting_notes" in notes and "todo_list" in notes
    assert "references/格式.md" in notes


def test_learning_suggestions_name_missing_fields_and_keep_unknown_hints():
    from skillhub.study_audit import advice

    reason, tip = advice("DOC202", "contract is missing fields: name, kind.", "")
    assert "name" in reason and "kind" in reason and "输入" not in reason
    assert "名称" in tip and "类型" in tip
    assert advice("NEW", "new reason", "new advice") == ("new reason", "new advice")


def test_study_uses_the_selected_main_file_and_concrete_loading_points(sample):
    _, folder, _ = sample
    (folder / "assets").mkdir()
    (folder / "assets/周报.md").write_text("## 本周要点")
    (folder / "references/补充.md").write_text("未引用")
    (folder / "SKILL.md").write_text(
        MAIN.replace(
            "调用 `scripts/build.py`", "运行 `python3 scripts/build.py --format md`"
        )
        + "## 输出格式\n若需要周报，按 assets/周报.md 填写。\n"
        + "## 限制\n不要发送。\n"
        + "```\n演示 `references/补充.md`\n```\n"
        + "见 [外站](https://example.invalid/references/补充.md)。\n"
    )
    lesson = call(sample, "study-case")
    assert lesson["card"]["name"]["text"] == "notes"
    assert lesson["card"]["name"]["line"] == 2
    assert lesson["card"]["body"]["line"] == 6
    assert "输出格式" in str(lesson["card"]["sections"])
    assert "限制" in str(lesson["card"]["sections"])
    links = {e["file"]: e for e in lesson["uses"]}
    assert lesson["steps"][1]["links"] == ["scripts/build.py"]
    assert links["scripts/build.py"]["line"] == 8
    assert "若需要周报" in links["assets/周报.md"]["text"]
    assert links["references/格式.md"]["line"] == 7
    assert "references/补充.md" not in links
    assert "references/补充.md" in str(lesson["roles"])


def test_study_does_not_invent_loading_or_steps_for_single_file(sample):
    _, folder, _ = sample
    (folder / "SKILL.md").write_text("# 记录要点\n写三条明细。\n")
    lesson = call(sample, "study-case")
    assert not lesson["uses"] and not lesson["steps"]
    assert lesson["card"]["body"]["line"] == 1
    assert lesson["card"]["name"] is None


def test_script_and_resource_guidance_cites_their_own_files(sample):
    _, folder, _ = sample
    (folder / "references/格式.md").write_text("# 会议记录\n## 责任人\n## 日期")
    lesson = call(sample, "study-case")
    notes = lesson["file_notes"]
    assert notes["scripts/build.py"][0]["text"] == "按负责人分组。"
    assert [(e["text"], e["line"]) for e in notes["references/格式.md"]] == [
        ("会议记录", 1),
        ("责任人", 2),
        ("日期", 3),
    ]
    assert "templates/result.md" not in notes
    assert all(e["path"] == path for path, parts in notes.items() for e in parts)


def test_alert_audit_is_opt_in_bound_to_sources_and_session(sample, monkeypatch):
    from test_learner import client
    from skillhub import study_audit

    root, folder, key = sample
    seen = []

    def fake(src, digest):
        seen.append(src)
        return {
            "status": "checked",
            "security": "review",
            "scanned": 3,
            "partial": True,
            "source": str(src),
            "digest": digest,
            "issues": [{"reason": "not in summary"}],
        }

    monkeypatch.setattr(study_audit, "inspect", fake)
    with client(studio.handler(root)) as call:
        assert "/alerts.js" in call("/") and "alertModel" in call("/alerts.js")
        assert not call("/api/state")["security_checks"] and not seen
        call("/api/security-check", {"items": [key]}, code=400)
        monkeypatch.setenv("SKILLHUB_ENGINEERING_CLI", "/trusted")
        for body in [
            {"items": [key, key]},
            {"items": [key, "not-in-scan"]},
            {"path": str(folder)},
            {"items": []},
            {"items": [key] * 5},
        ]:
            call("/api/security-check", body, code=400)
        assert not seen
        check = call("/api/security-check", {"items": [key]})["security_checks"]
        assert check[key]["status"] == "review" and check[key]["partial"]
        assert "not in summary" not in str(check) and str(folder) not in str(check)
        assert call("/api/state")["security_checks"] == check and seen == [folder]
        (folder / "SKILL.md").write_text("# New\n")
        assert not call("/api/state")["security_checks"]
        digest = call("/api/study-case", {"item": key})["digest"]
        call("/api/study-audit", {"item": key, "digest": digest})
        assert call("/api/state")["security_checks"][key]["status"] == "review"
        monkeypatch.setattr(
            study_audit, "inspect", lambda *_: {"status": "unavailable"}
        )
        call("/api/study-audit", {"item": key, "digest": digest})
        assert call("/api/state")["security_checks"][key]["status"] == "failed"
        assert (
            call("/api/security-check", {"items": [key]})["security_checks"][key][
                "status"
            ]
            == "failed"
        )
    with client(studio.handler(root)) as other:
        assert not other("/api/state")["security_checks"]
    with client(studio.handler(root, None, True)) as practice:
        practice("/api/security-check", {"items": [key]}, code=400)
