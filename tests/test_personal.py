"""Each test uses its own HOME. Private metadata must never enter a Skill."""

import pytest
from test_locations import isolate_home
from skillhub import studio, library
from skillhub.bootstrap import initialize


def sample_home(tmp_path, monkeypatch):
    home = tmp_path / "user"
    home.mkdir()
    isolate_home(home, monkeypatch)
    root = home / ".skillhub"
    initialize(root)
    source = home / "original" / "meeting"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text("# Notes")
    library.register(root, source)
    for name in [".codex", ".claude"]:
        path = home / name / "skills" / "meeting"
        path.parent.mkdir(parents=True)
        path.symlink_to(source)
    other = home / ".workbuddy/skills/meeting"
    other.mkdir(parents=True)
    (other / "SKILL.md").write_text("# Other")
    return root, home, source


local = pytest.fixture(sample_home)


def find(root, source):
    return next(
        i
        for i in studio.snapshot(root, None, False)["catalog"]["items"]
        if i["source"] == str(source)
    )


def save(root, item, **values):
    return studio.manage(
        root,
        "personal-save",
        dict(
            item=item["id"],
            revision=item.get("personal", {}).get("revision", 0),
            changes=values,
        ),
        False,
    )


def test_personal_persists_for_one_original_across_agents(local):
    root, home, source = local
    row = find(root, source)
    assert len(row["entries"]) == 2
    user_note = "适合周报 <b>原话</b>"
    out = save(
        root,
        row,
        note=user_note,
        tags=[" 周报 ", "work", "Work", "周报"],
        favorite=True,
        rating=4,
        opinion="好用",
        stage="待学习",
        example="按负责人分组",
    )
    loaded = find(root, source)
    assert loaded["personal"] == out["personal"]
    assert loaded["personal"]["tags"] == ["周报", "work"]
    assert loaded["personal"]["note"] == user_note
    assert loaded["personal"]["rating"] == 4
    assert not find(root, home / ".workbuddy/skills/meeting").get("personal")
    assert (source / "SKILL.md").read_text() == "# Notes" and len(
        list(source.iterdir())
    ) == 1
    assert not any(p.suffix == ".sqlite3" for p in root.rglob("*"))
    with pytest.raises(ValueError, match="刷新"):
        save(root, row, note="old")
    assert save(root, loaded, favorite=False)["personal"]["note"] == user_note


@pytest.mark.parametrize(
    "bad",
    [
        {"rating": 6},
        {"rating": True},
        {"tags": ["ok", 2]},
        {"note": "n" * 4001},
        {"favorite": 1},
        {"opinion": "fake"},
        {"stage": "fake"},
        {"source": "somewhere"},
        {"tags": ["long" * 15]},
    ],
)
def test_validate_all_fields(local, bad):
    root, _, source = local
    with pytest.raises(ValueError):
        save(root, find(root, source), **bad)


def test_practice_and_unregistered_target_forbidden(local):
    root, home, source = local
    row = find(root, source)
    with pytest.raises(ValueError):
        studio.manage(
            root,
            "personal-save",
            dict(item=row["id"], revision=0, changes=dict(favorite=True)),
            True,
        )
    with pytest.raises(ValueError):
        save(root, {"id": "outside"}, note="never")
    assert not (home / ".local/share/skill-hub/personal").exists()


@pytest.fixture
def workspace_browser(local):
    from http.server import ThreadingHTTPServer
    import threading

    pw = pytest.importorskip("playwright.sync_api")
    root, _, _ = local
    with (
        pw.sync_playwright() as p,
        ThreadingHTTPServer(("127.0.0.1", 0), studio.handler(root)) as srv,
    ):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.set_default_timeout(3600)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://127.0.0.1:" + str(srv.server_port) + "/#installed")
            yield page, srv
            assert not errors, errors
        finally:
            browser.close()
            srv.shutdown()


def test_private_notebook_in_workspace(workspace_browser):
    page, srv = workspace_browser
    row = page.locator(".locRow").filter(has_text="original/meeting")

    def b(n):
        return page.locator("dialog[open]").get_by_role("button", name=n, exact=True)

    row.get_by_role("button", name="收藏 meeting", exact=True).click()
    row.get_by_role("button", name="取消收藏 meeting").wait_for()
    row.get_by_role("button", name="查看与学习", exact=True).click()
    b("我的笔记").click()
    page.get_by_label("场景标签", exact=True).fill("周报，团队")
    page.get_by_label("使用备注", exact=True).fill("排版很好 <i>不猜日期</i>")
    page.get_by_label("调用示例", exact=True).fill("请整理行动项")
    b("4 星").click()
    page.get_by_label("使用感受", exact=True).select_option(label="好用")
    page.get_by_label("学习状态", exact=True).select_option(label="已掌握")
    b("保存笔记").click()
    page.get_by_text("笔记已保存到本机", exact=True).wait_for()
    b("使用统计").click()
    page.locator(".activityPanel:visible").wait_for()
    for w in (1280, 768, 390, 320):
        page.set_viewport_size({"width": w, "height": 790})
        for name in ("我的笔记", "使用统计"):
            b(name).click()
            assert page.evaluate(
                '[...document.querySelectorAll("dialog[open],.notebook,.activityPanel,.starScale,.studyTop")].every(e => e.scrollWidth <= e.clientWidth+1)'
            )
    page.keyboard.press("Escape")
    page.reload()
    row.get_by_role("button", name="取消收藏 meeting").wait_for()
    page.get_by_role("searchbox", name="搜索技能库").fill("不猜日期")
    assert page.locator(".locRow:not(.columnNames)").count() == 1
    page.get_by_role("searchbox", name="搜索技能库").fill("")
    page.get_by_role("button", name="更多筛选").click()
    page.get_by_label("按标签筛选").select_option(label="周报")
    assert page.locator(".locRow:not(.columnNames)").count() == 1
    page.goto("http://127.0.0.1:" + str(srv.server_port) + "/usage")
    b("读取所选记录").click()
    b("刷新统计").wait_for()
    assert page.locator(".usageCard").count() == 4
    assert page.locator(".usageMetric").count() == 3
    assert page.locator(".usageLatest").get_by_text("暂无记录").count() == 1
    page.keyboard.press("Escape")


def test_row_opens_own_counts_and_notes(local, workspace_browser):
    page, _ = workspace_browser
    _, _, source = local
    from skillhub import usage_receiver
    import time

    def action(scope, label):
        return scope.get_by_role("button", name=label, exact=True)

    dialog = page.locator("#modal[open]")
    scope = page.locator(".locRow").filter(has_text="original/meeting")
    other = page.locator(".locRow").filter(has_text=".workbuddy/skills/meeting")
    for button in ("我的笔记", "使用统计"):
        assert (
            action(scope, button).locator("svg path").get_attribute("d").startswith("M")
        )
    action(scope, "我的笔记").click()
    assert dialog.locator(".notebook").is_visible()
    assert str(source) in dialog.locator(".studyPath").inner_text()
    dialog.get_by_label("使用备注", exact=True).fill("只用于团队周会")
    action(dialog, "保存笔记").click()
    dialog.get_by_text("笔记已保存到本机", exact=True).wait_for()
    page.keyboard.press("Escape")
    action(other, "我的笔记").click()
    assert dialog.get_by_label("使用备注", exact=True).input_value() == ""
    page.keyboard.press("Escape")
    usage_receiver.save("codex", "meeting", "session", "turn", int(time.time()))
    action(page, "全库使用统计").click()
    action(dialog, "读取所选记录").click()
    dialog.locator(".rankRow").wait_for()
    page.keyboard.press("Escape")
    assert "近 30 天使用 1 次" in scope.locator(".usageShortcut").inner_text()
    assert "近 30 天暂无记录" in other.inner_text()
    for row, want in [(scope, "使用 1 次"), (other, "暂无记录")]:
        action(row, "使用统计").click()
        assert dialog.locator(".activityPanel").is_visible()
        assert want in dialog.locator(".usageMetric").nth(1).inner_text()
        assert not dialog.locator(".usageRank,.agentChoices").count()
        assert "全库" not in dialog.locator(".usageCards").inner_text()
        page.keyboard.press("Escape")
    scope.locator(".skillTitle").click()
    for label in ("使用统计", "我的笔记"):
        action(dialog.locator(".pathActions"), label).click()
        assert action(dialog, label).get_attribute("aria-pressed") == "true"
        action(dialog, "返回路径").click()
        assert dialog.locator(".pathActions").is_visible()
    page.keyboard.press("Escape")
    action(scope, "我的笔记").click()
    assert dialog.get_by_label("使用备注", exact=True).input_value() == "只用于团队周会"
    page.keyboard.press("Escape")


def test_read_only_skill_is_visible_in_recent_and_top_skills(local, workspace_browser):
    import time
    import json

    root, home, source = local
    page, _ = workspace_browser
    now = int(time.time())
    log = home / ".gemini/antigravity/brain/r/.system_generated/logs/transcript.jsonl"
    log.parent.mkdir(parents=True)
    entries = [
        {
            "created_at": now - days * 86400,
            "type": "PLANNER_RESPONSE",
            "status": "DONE",
            "source": "MODEL",
            "step_index": i,
            "tool_calls": [
                {"name": "read_file", "args": {"Path": str(source / "SKILL.md")}}
            ],
        }
        for i, days in enumerate([0, 0, 10])
    ]
    log.write_text("\n".join(map(json.dumps, entries)))
    page.get_by_role("button", name="全库使用统计").click()
    dialog = page.locator("#modal[open]")
    dialog.get_by_role("button", name="读取所选记录").click()
    dialog.locator(".rankRow").wait_for()
    for view in ("global", "single"):
        if view == "single":
            dialog.locator(".rankRow").first.click()
            dialog.locator(".activityPanel:visible").wait_for()
        metrics = dialog.locator(".usageMetric")
        assert metrics.count() == 3
        for i, period, count in [(0, 7, 2), (1, 30, 3)]:
            s = metrics.nth(i).inner_text()
            assert f"近 {period} 天" in s and f"使用 {count} 次" in s
        assert "暂无记录" not in dialog.locator(".usageMetrics").inner_text()
        for selector in (".usageMetrics", ".usageCards"):
            result = dialog.locator(selector).inner_text()
            assert "调用" not in result and "读取" not in result
        assert dialog.locator(".usageLine").all_inner_texts() == ["使用 3 次"]
        assert "反重力" in dialog.locator(".usageLatest").inner_text()
        assert "仅有读取记录" not in dialog.inner_text()
        for w in (1240, 770, 390, 320):
            page.set_viewport_size({"width": w, "height": 800})
            assert page.evaluate(
                """[...document.querySelectorAll('.activityPanel,.usageMetric,.usageCard')].every(el=>el.scrollWidth<=el.clientWidth+1)"""
            )
    page.keyboard.press("Escape")
    page.get_by_role("button", name="更多筛选").click()
    page.get_by_label("使用情况", exact=True).select_option(label="近 7 天使用过")
    assert page.locator(".locRow:not(.columnNames)").count() == 1
    assert "original/meeting" in page.locator(".locRow:not(.columnNames)").inner_text()
    shortcut = page.locator(".locRow .usageShortcut")
    assert "近 30 天使用 3 次" in shortcut.inner_text()
    assert "最近使用" in shortcut.inner_text()
    shortcut.click()
    assert "使用 3 次" in dialog.locator(".usageMetric").nth(1).inner_text()
    assert dialog.locator(".usageLatest strong").inner_text() in shortcut.inner_text()


def test_day_only_card_shows_no_fictitious_count(local, workspace_browser):
    import json
    from datetime import datetime

    _, home, _ = local
    page, _ = workspace_browser
    date = datetime.now().date().isoformat()
    (home / ".workbuddy/usage-log.json").write_text(
        json.dumps(
            {
                "skills": {
                    "meeting": {"type": "skill", "id": "meeting", "recentDates": [date]}
                }
            }
        )
    )
    page.get_by_role("button", name="全库使用统计").click()
    dialog = page.locator("#modal[open]")
    dialog.get_by_role("button", name="读取所选记录").click()
    dialog.locator(".rankRow").wait_for()
    for selector in (".usageMetrics", ".usageCards"):
        result = dialog.locator(selector).inner_text()
        assert "使用 1 天" in result
        assert " 次" not in result and "00:00" not in result
    page.keyboard.press("Escape")
    row = page.locator(".locRow").filter(has_text=".workbuddy/skills/meeting")
    usage = row.locator(".usageShortcut").inner_text()
    assert "近 30 天使用 1 天" in usage and "最近使用" in usage
    assert "次" not in usage and "00:00" not in usage


def write_skill_reads(home, visits):
    import json

    log = home / ".gemini/antigravity/brain/run/.system_generated/logs/transcript.jsonl"
    log.parent.mkdir(parents=True)
    with log.open("w") as out:
        for step, (path, when) in enumerate(visits):
            event = dict(
                created_at=when,
                type="PLANNER_RESPONSE",
                status="DONE",
                source="MODEL",
                step_index=step,
                tool_calls=[
                    dict(name="read_file", args={"Path": str(path / "SKILL.md")})
                ],
            )
            print(json.dumps(event), file=out)


def enable_usage_summary(page):
    page.get_by_role("button", name="全库使用统计").click()
    page.get_by_role("button", name="读取所选记录").click()
    page.locator(".rankRow").first.wait_for()
    page.keyboard.press("Escape")


def test_usage_order_sorts_filtered_rows_before_pagination(local, workspace_browser):
    import json
    import time
    from datetime import datetime

    _, home, _ = local
    page, _ = workspace_browser
    assert not page.locator(".locRow .usageShortcut").count()
    now = int(time.time())
    visits = []
    for n in range(1, 26):
        path = home / ".codex/skills" / f"demo-{n:02d}"
        path.mkdir()
        (path / "SKILL.md").write_text("# Demo")
        # The two most popular Skills have equal counts. The newer one wins.
        visits.extend([(path, now - 200 + n)] * min(n, 24))
    write_skill_reads(home, visits)
    (home / ".workbuddy/usage-log.json").write_text(
        json.dumps(
            {
                "skills": {
                    "meeting": {
                        "type": "skill",
                        "id": "meeting",
                        "recentDates": [datetime.now().date().isoformat()],
                    }
                }
            }
        )
    )
    page.reload()
    enable_usage_summary(page)
    order = page.get_by_role("combobox", name="排序方式", exact=True)
    assert order.is_visible() and not page.locator(".libraryPanel").is_visible()
    rows = page.locator(".locRow:not(.columnNames)")
    titles = rows.locator(".skillTitle")
    before = titles.all_inner_texts()
    assert len(before) == 24
    order.select_option(label="近 30 天使用次数从多到少")
    assert titles.all_inner_texts()[:3] == ["demo-25", "demo-24", "demo-23"]
    assert "近 30 天使用 24 次" in rows.first.inner_text()
    page.get_by_role("button", name="下一页", exact=True).click()
    assert titles.first.inner_text() == "demo-01"
    assert "使用 1 天" in rows.nth(1).inner_text()
    assert "近 30 天暂无记录" in rows.nth(2).inner_text()
    order.select_option(label="近 30 天使用次数从少到多")
    assert titles.all_inner_texts()[:2] == ["demo-01", "demo-02"]
    page.get_by_role("searchbox", name="搜索技能库").fill("demo-2")
    assert titles.all_inner_texts() == [
        "demo-20",
        "demo-21",
        "demo-22",
        "demo-23",
        "demo-25",
        "demo-24",
    ]
    order.select_option(label="最近使用优先")
    assert titles.first.inner_text() == "demo-25"
    page.get_by_role("button", name="重置", exact=True).click()
    assert order.input_value() == "" and titles.all_inner_texts() == before


def test_usage_visible_for_uninstalled_original(local, workspace_browser):
    import time

    root, home, _ = local
    page, _ = workspace_browser
    path = home / "original" / "uninstalled"
    path.mkdir()
    (path / "SKILL.md").write_text("# Local")
    library.register(root, path)
    write_skill_reads(home, [(path, int(time.time()))])
    page.reload()
    page.get_by_role("button", name="已下载未安装").click()
    enable_usage_summary(page)
    page.get_by_role("combobox", name="排序方式").select_option(
        label="近 30 天使用次数从多到少"
    )
    shortcut = page.locator(".waitingTable .usageShortcut")
    assert (
        "近 30 天使用 1 次" in shortcut.inner_text()
        and "最近使用" in shortcut.inner_text()
    )
    for width in (1320, 880, 650, 390, 320):
        page.set_viewport_size({"width": width, "height": 830})
        assert page.evaluate(
            """[...document.querySelectorAll(".personalControls,.usageShortcut,.skillIdentity")].every(x=>x.scrollWidth<=x.clientWidth+1)"""
        )
