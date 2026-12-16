import pytest
import time
from skillhub import usage_receiver as rx
from test_personal import find, sample_home
from test_usage import write_log, sync

local = pytest.fixture(sample_home)


def event(s):
    def attr(k, v):
        return dict(key=k, value=dict(stringValue=v))

    values = {
        "event.name": "codex.skill_invocation",
        "skill.name": "meeting",
        "turn.id": "turn-one",
        "conversation.id": "session-one",
        "skill.invocation_type": "explicit",
        "tool_output": "VERY PRIVATE",
    }
    rec = dict(
        timeUnixNano=str(int(time.time() * 1e9)),
        attributes=[attr(k, v) for k, v in {**values, **s}.items()],
    )
    return {"resourceLogs": [{"scopeLogs": [{"logRecords": [rec]}]}]}


def test_collect_only_skill_signals_and_dedupe(local):
    root, home, source = local
    rx.codex(event({"event.name": "codex.user_prompt"}))
    rx.claude(
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Read",
            "tool_input": {"skill": "meeting"},
        }
    )
    assert not rx.signal_file().exists()
    for kind in ("explicit", "implicit"):
        rx.codex(event({"skill.invocation_type": kind}))
    observed = event({"turn.id": "turn-two"})
    rec = observed["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]
    rec["observedTimeUnixNano"] = rec["timeUnixNano"]
    rec["timeUnixNano"] = "0"
    rx.codex(observed)
    hook = {
        "hook_event_name": "PostToolUse",
        "session_id": "281",
        "tool_use_id": "cc1",
        "tool_name": "Skill",
        "tool_input": {"skill": "meeting", "args": "VERY PRIVATE"},
    }
    rx.claude(hook)
    rx.claude(hook)
    cc = dict(
        timestamp=int(time.time()),
        type="assistant",
        sessionId="281",
        message={
            "content": [
                {
                    "type": "tool_use",
                    "id": "cc1",
                    "name": "Skill",
                    "input": {"skill": "meeting"},
                }
            ]
        },
    )
    write_log(home / ".claude/projects/room/session.jsonl", [cc])
    saved = rx.signal_file().read_bytes()
    assert not any(
        t in saved for t in (b"meeting", b"turn-two", b"session-one", b"VERY PRIVATE")
    )
    for _ in range(2):
        sync(root, "codex", "claude-code")
        usage = find(root, source)["usage"]
        assert usage["calls"] == 3
        assert usage["agents"]["codex"]["calls"] == 2
        assert usage["agents"]["claude-code"]["calls"] == 1
    assert rx.signal_file().stat().st_mode & 0o077 == 0


def test_receiver_rejects_other_events_and_stale(local):
    rx.codex(event({"event.name": "codex.tool_result"}))
    rx.codex(event({"turn.id": ""}))
    rx.codex(event({"skill.name": ""}))
    rx.claude(
        {
            "hook_event_name": "PreToolUse",
            "session_id": "2",
            "tool_use_id": "cc1",
            "tool_name": "Skill",
            "tool_input": {"skill": "meeting"},
        }
    )
    assert not rx.signal_file().exists()
    e = event({})
    e["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["timeUnixNano"] = (
        "1600000000000000000"
    )
    rx.codex(e)
    assert not rx.signal_file().exists()
