import json
import sqlite3
import time
from datetime import datetime, timezone

import pytest
from skillhub import studio
from test_personal import find, sample_home

local = pytest.fixture(sample_home)


def write_log(file, rows):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def sync(root, *agents):
    return studio.manage(
        root, "usage-refresh", dict(agents=list(agents), consent=True), False
    )


def test_usage_four_sources_are_isolated(local):
    root, home, source = local
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    ms = int(now.timestamp() * 1000)
    codex = home / ".codex/sessions/2026/12/16/rollout-a.jsonl"
    codex_event = dict(
        timestamp=stamp,
        type="event_msg",
        payload={"type": "skill_invocation", "skill_name": "meeting", "turn_id": "a"},
    )
    write_log(
        codex,
        [
            codex_event,
            codex_event,
            dict(
                timestamp=stamp,
                type="response_item",
                payload={
                    "type": "message",
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": "please invoke meeting /meeting"}
                    ],
                },
            ),
        ],
    )
    claude = home / ".claude/projects/test/room.jsonl"
    cc = dict(
        timestamp=stamp,
        type="assistant",
        sessionId="23",
        message={
            "content": [
                {
                    "type": "tool_use",
                    "id": "tool1",
                    "name": "Skill",
                    "input": {"skill": "meeting", "args": "private-raw-42"},
                }
            ]
        },
    )
    write_log(claude, [cc, cc, dict(cc, timestamp="2001-01-10T01:00:00Z")])
    wb = home / ".workbuddy/projects/test/room.jsonl"
    call = dict(
        timestamp=ms,
        type="function_call",
        sessionId="work",
        callId="123",
        name="Skill",
        arguments=json.dumps({"skill": "meeting"}),
    )
    write_log(
        wb,
        [
            call,
            dict(call, type="function_call_result", status="completed"),
            dict(call, callId="no", name="Edit"),
        ],
    )
    ag = (
        home
        / ".gemini/antigravity/brain/session/.system_generated/logs/transcript.jsonl"
    )
    read = {"name": "read_file", "args": {"Path": str(source / "SKILL.md")}}
    event = dict(
        created_at=stamp,
        status="DONE",
        source="MODEL",
        type="PLANNER_RESPONSE",
        step_index=55,
        tool_calls=[
            dict(read, args={"Path": json.dumps(str(source / "SKILL.md"))}),
            dict(read, name="edit_file"),
        ],
    )
    write_log(
        ag, [event, event, dict(event, status="FAILED"), dict(event, source="USER")]
    )
    assert not find(root, source).get("usage")
    with pytest.raises(ValueError):
        studio.manage(root, "usage-refresh", dict(agents=["codex"]), False)
    for _ in range(2):
        res = sync(root, "claude-code", "codex", "workbuddy", "antigravity")
        assert "private-raw-42" not in json.dumps(res)
        orig = find(root, source)["usage"]
        assert orig["calls"] == 2 and orig["week"] == 2 and orig["reads"] == 1
        assert orig["uses"] == orig["weekUses"] == 3
        assert res["activity"]["total"]["uses"] == 4
        assert orig["agents"]["codex"]["calls"] == 1
        assert orig["agents"]["antigravity"]["calls"] == 0
        assert find(root, home / ".workbuddy/skills/meeting")["usage"]["calls"] == 1
    from skillhub import personal

    saved = personal.database(root).read_bytes()
    assert b"private-raw-42" not in saved and b"please invoke" not in saved
    assert str(source).encode() not in saved
    sync(root, "workbuddy")
    assert not find(root, source).get("usage")
    sync(root)
    assert not find(root, home / ".workbuddy/skills/meeting").get("usage")


def test_read_actions_not_inferred_as_calls(local):
    root, home, source = local
    sql = home / ".codex/thread_history_1.sqlite"
    with sqlite3.connect(sql) as db:
        db.execute(
            "CREATE TABLE thread_items(item_type,thread_id,turn_id,item_json,created_at_ms)"
        )
        for _ in range(2):
            db.execute(
                "insert into thread_items values(?,?,?,?,?)",
                (
                    "commandExecution",
                    "thr",
                    "turn",
                    json.dumps(
                        dict(
                            exitCode=0,
                            status="completed",
                            commandActions=[
                                dict(type="read", path=str(source / "SKILL.md"))
                            ],
                        )
                    ),
                    int(time.time() * 1000),
                ),
            )
    sync(root, "codex")
    u = find(root, source)["usage"]
    assert u["reads"] == 1 and u["calls"] == 0 and u["last"] == 0
    assert u["weekReads"] == u["days"] == u["weekDays"] == 1
    assert u["uses"] == u["weekUses"] == 1
    assert u["lastUsed"] == u["lastRead"] > 0
    assert (u["lastAgent"], u["lastKind"]) == ("codex", "read")


def test_ambiguous_name_and_symlink_not_counted(local):
    root, home, source = local
    link = home / ".codex/skills/another"
    link.mkdir()
    (link / "SKILL.md").write_text("# Unrelated")
    event = dict(
        type="event_msg",
        timestamp=datetime.now(timezone.utc).isoformat(),
        payload={"type": "skill_invocation", "turn_id": "1", "skill_name": "meeting"},
    )
    file = home / ".codex/sessions/2026/12/01/rollout-a.jsonl"
    write_log(file, [event])
    (home / ".agents/skills/meeting").mkdir(parents=True)
    (home / ".agents/skills/meeting/SKILL.md").write_text("Other")
    foreign = home / "elsewhere"
    write_log(
        foreign,
        [
            dict(
                event,
                payload={
                    "type": "skill_invocation",
                    "skill_name": "another",
                    "turn_id": "2",
                },
            )
        ],
    )
    (file.parent / "rollout-b.jsonl").symlink_to(foreign)
    summary = sync(root, "codex")["activity"]
    assert summary["sources"]["codex"]["unmatched"] >= 1
    assert not find(root, source).get("usage")
    assert not find(root, link).get("usage")
    with pytest.raises(ValueError):
        sync(root, "invented")
    with pytest.raises(ValueError):
        studio.manage(
            root, "usage-refresh", {"agents": ["codex"], "consent": True}, True
        )


def test_usage_periods_include_both_evidence_types(local, monkeypatch):
    from skillhub import personal, usage

    root, home, source = local
    item = find(root, source)
    other = find(root, home / ".workbuddy/skills/meeting")
    now = int(datetime(2026, 12, 16, 12).timestamp())
    monkeypatch.setattr(usage.time, "time", lambda: now)
    week_start = int(datetime(2026, 12, 10).timestamp())
    month_start = int(datetime(2026, 11, 17).timestamp())
    sync(root, "codex", "antigravity", "workbuddy")
    events = [
        (item["id"], "codex", "read", "a", now - 300),
        (item["id"], "codex", "call", "b", now - 301),
        (item["id"], "antigravity", "read", "c", week_start - 1),
        (item["id"], "antigravity", "read", "d", week_start),
        (item["id"], "codex", "call", "e", month_start),
        (item["id"], "codex", "read", "outdated", month_start - 1),
        (item["id"], "codex", "read", "future", now + 1),
        (other["id"], "workbuddy", "call", "f", now - 10),
    ]
    with personal.connect(root, True) as db:
        db.executemany("INSERT INTO events VALUES(?,?,?,?,?)", events)
    state = studio.snapshot(root, None, False)
    u = next(i["usage"] for i in state["catalog"]["items"] if i["id"] == item["id"])
    assert (u["week"], u["weekReads"], u["calls"], u["reads"]) == (1, 2, 2, 3)
    assert (u["lastUsed"], u["lastKind"], u["lastAgent"]) == (
        now - 300,
        "read",
        "codex",
    )
    assert u["last"] == now - 301 and u["lastRead"] == now - 300
    assert (u["days"], u["weekDays"]) == (4, 2)
    assert (u["uses"], u["weekUses"]) == (5, 3)
    agent = state["activity"]["sources"]["antigravity"]
    assert (agent["weekReads"], agent["reads"]) == (1, 2)
    assert u["agents"]["antigravity"]["weekReads"] == 1
    total = state["activity"]["total"]
    assert (total["week"], total["weekReads"], total["calls"], total["reads"]) == (
        2,
        2,
        3,
        3,
    )
    assert total["days"] == 4
    assert (total["uses"], total["weekUses"]) == (6, 4)
    assert (total["lastUsed"], total["lastKind"], total["lastAgent"]) == (
        now - 10,
        "call",
        "workbuddy",
    )


def test_day_only_does_not_invent_counts_or_precision(local):
    root, home, _ = local
    day = datetime.now().date().isoformat()
    (home / ".workbuddy/usage-log.json").write_text(
        json.dumps(
            {
                "skills": {
                    "any": {"type": "skill", "id": "meeting", "recentDates": [day, day]}
                }
            }
        )
    )
    u = sync(root, "workbuddy")["activity"]["total"]
    assert u["calls"] == u["reads"] == u["week"] == u["weekReads"] == 0
    assert u["uses"] == u["weekUses"] == 0
    assert u["lastDay"] == day and u["lastKind"] == "day" and u["days"] == 1


def test_turn_counts_once_across_receiver_and_index(local):
    from skillhub import usage_receiver

    root, home, source = local
    now = int(time.time())
    usage_receiver.save("codex", "meeting", "chat", "turn1", now - 12)
    sql = home / ".codex/thread_history_1.sqlite"
    with sqlite3.connect(sql) as db:
        db.execute(
            "CREATE TABLE thread_items(item_type,thread_id,turn_id,item_json,created_at_ms)"
        )
        for turn in ("turn1", "turn2"):
            action = {
                "exitCode": 0,
                "commandActions": [{"type": "read", "path": str(source / "SKILL.md")}],
            }
            db.execute(
                "INSERT INTO thread_items VALUES(?,?,?,?,?)",
                ("commandExecution", "chat", turn, json.dumps(action), now * 1000),
            )
    for _ in range(2):
        activity = sync(root, "codex")["activity"]
        u = find(root, source)["usage"]
        for summary in (
            activity["total"],
            activity["sources"]["codex"],
            u,
            u["agents"]["codex"],
        ):
            assert summary["calls"] == 1 and summary["reads"] == 2
            assert summary["uses"] == summary["weekUses"] == 2
            assert summary["lastUsed"] == now


def test_uses_group_by_original_and_agent_with_latest_activity_date(local, monkeypatch):
    from skillhub import personal, usage

    root, home, source = local
    item = find(root, source)["id"]
    other = find(root, home / ".workbuddy/skills/meeting")["id"]
    now = int(datetime(2026, 12, 16, 12).timestamp())
    monkeypatch.setattr(usage.time, "time", lambda: now)
    sync(root, "codex", "antigravity")
    start = int(datetime(2026, 12, 10).timestamp())
    with personal.connect(root, True) as db:
        db.executemany(
            "INSERT INTO events VALUES(?,?,?,?,?)",
            [
                (item, "codex", "call", "same", start - 1),
                (item, "codex", "read", "same", start),
                (item, "codex", "call", "different", start - 20),
                (item, "antigravity", "read", "same", start),
                (other, "codex", "read", "same", start),
            ],
        )
    state = studio.snapshot(root, None, False)
    u = next(i["usage"] for i in state["catalog"]["items"] if i["id"] == item)
    assert (u["uses"], u["weekUses"]) == (3, 2)
    assert (u["agents"]["codex"]["uses"], u["agents"]["codex"]["weekUses"]) == (2, 1)
    assert state["activity"]["sources"]["codex"]["uses"] == 3
    total = state["activity"]["total"]
    assert (total["uses"], total["weekUses"]) == (4, 3)
    assert total["lastUsed"] == start
