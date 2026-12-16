"""End-to-end exercise for an extracted student ZIP. Only create data inside a new home."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import ctypes
import json
import os
import platform
import re
import signal
import subprocess
import sys
import tempfile
import urllib.request


WINDOWS = sys.platform == "win32"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


@contextmanager
def launch(kit, home, practice=False, offline=False):
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "BROWSER": "true %s",
        "PYTHONUNBUFFERED": "1",
    }
    for name in (
        "SKILLHUB_HOME",
        "SKILLHUB_ENGINEERING_CLI",
        "VIRTUAL_ENV",
        "PYTHONPATH",
    ):
        env.pop(name, None)
    opts = {}
    if WINDOWS:
        env["LOCALAPPDATA"] = str(home / "AppData/Local")
        env["APPDATA"] = str(home / "AppData/Roaming")
        env["PATH"] = (
            os.environ["SystemRoot"] + r"\System32;" + os.environ["SystemRoot"]
        )
        cmd = [
            os.environ["COMSPEC"],
            "/d",
            "/c",
            "Practice-Windows.bat" if practice else "SkillHub-Windows.bat",
        ]
        opts["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
        opts["start_new_session"] = True
        cmd = ["bash", "打开练习.command" if practice else "打开我的技能库.command"]
    if offline:
        env.update(
            UV_OFFLINE="1",
            HTTPS_PROXY="http://127.0.0.1:1",
            HTTP_PROXY="http://127.0.0.1:1",
        )
    log = home / "launch.log"
    with log.open("wb") as err:
        proc = subprocess.Popen(
            cmd,
            cwd=kit,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err,
            **opts,
        )
        try:
            proc.stdin.write(b"\r\n" if WINDOWS else b"\n")
            proc.stdin.close()
            output = bytearray()
            for line in proc.stdout:
                output.extend(line)
                found = re.search(rb"http://127\.0\.0\.1:\d+", line)
                if found:
                    url = found[0].decode()
                    break
            else:
                raise RuntimeError(
                    output[-1200:].decode("utf-8", "replace")
                    + log.read_text(encoding="utf-8", errors="replace")[-1400:]
                )

            def api(route, **data):
                headers = {
                    "Content-Type": "application/json",
                    "X-Skill-Hub": "studio",
                    "Origin": url,
                }
                request = urllib.request.Request(
                    url + "/api/" + route,
                    json.dumps(data).encode() if data else None,
                    headers,
                )
                try:
                    with opener.open(request, timeout=20) as response:
                        return json.load(response)
                except urllib.error.HTTPError as exc:
                    raise AssertionError((route, exc.code, exc.read()[:600])) from exc

            state = api("state")
            assert (
                state["practice"] == practice
                and state["version"] == kit.name.split("-")[-1]
            )
            assert state["windows"] is WINDOWS
            print(
                "START OK",
                "practice" if practice else "personal",
                "offline" if offline else "clean",
            )
            yield api
        finally:
            if proc.poll() is None:
                if WINDOWS:
                    subprocess.run(
                        ["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        check=False,
                    )
                else:
                    os.killpg(proc.pid, signal.SIGINT)
                proc.wait(timeout=20)


def add_logs(home, source):
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    name = source.name

    def log(relative, value):
        file = home / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(((json.dumps(value) + "\n") * 2).encode())

    log(
        ".codex/sessions/" + now.strftime("%Y/%m/%d") + "/rollout-learn.jsonl",
        dict(
            timestamp=stamp,
            type="event_msg",
            payload={"type": "skill_invocation", "skill_name": name, "turn_id": "t1"},
        ),
    )
    log(
        ".claude/projects/training/session.jsonl",
        dict(
            timestamp=stamp,
            type="assistant",
            sessionId="23",
            message=dict(
                content=[
                    dict(
                        type="tool_use",
                        id="tool1",
                        name="Skill",
                        input=dict(skill=name, args="classroom-private-argument"),
                    )
                ]
            ),
        ),
    )
    log(
        ".workbuddy/projects/test/room.jsonl",
        dict(
            timestamp=int(now.timestamp() * 1000),
            type="function_call",
            sessionId="work",
            callId="123",
            name="Skill",
            arguments=json.dumps({"skill": name}),
        ),
    )
    log(
        ".gemini/antigravity/brain/session/.system_generated/logs/transcript.jsonl",
        dict(
            created_at=stamp,
            status="DONE",
            source="MODEL",
            type="PLANNER_RESPONSE",
            step_index=55,
            tool_calls=[
                dict(name="read_file", args={"Path": str(source / "SKILL.md")})
            ],
        ),
    )


def install(api, source, project=None):
    params = dict(scope="global", key=source.name, agents=["workbuddy"])
    if project:
        params.update(
            scope="project", project=str(project), agents=["codex", "claude-code"]
        )
    plan = api("single-plan", **params)["plan"]
    paths = [Path(a["destination"]) for a in plan["actions"]]
    assert len(paths) == len(params["agents"]) and all(not p.exists() for p in paths)
    record = api(
        "single-apply", plan_id=plan["id"], confirmed=True, confirm_global=not project
    )["record"]
    assert record["status"] == "verified"
    # Re-verification checks the saved plan, including the platform-specific link kind.
    assert api("verify", record_id=record["id"])["verification"]["undo_available"]
    assert all(
        item.get("link_type", "symlink") == ("junction" if WINDOWS else "symlink")
        for item in record["created"]
    )
    assert all(p.resolve(strict=True) == source and p != source for p in paths)
    repeat = api("single-plan", **params)["plan"]
    assert all(a["action"] == "keep" for a in repeat["actions"])
    if WINDOWS:
        assert all(getattr(p.lstat(), "st_reparse_tag", 0) == 0xA0000003 for p in paths)
    return record["id"], paths, not project


def undo(api, entry):
    rid, paths, whole = entry
    assert api("verify", record_id=rid)["verification"]["undo_available"]
    api("undo", record_id=rid, confirm_global=whole)
    assert not any(os.path.lexists(p) for p in paths)
    print(
        "Reopen, verify and undo OK", len(paths), "junctions" if WINDOWS else "symlinks"
    )


def row(api, source):
    return next(
        r for r in api("state")["catalog"]["items"] if Path(r["source"]) == source
    )


def verify(kit):
    print(
        "System",
        platform.system(),
        platform.release(),
        platform.version(),
        platform.machine(),
        flush=True,
    )
    if WINDOWS:
        assert not ctypes.windll.shell32.IsUserAnAdmin(), "A standard user is required"
        print("Windows standard user confirmed", flush=True)
    import shutil

    home = Path(tempfile.mkdtemp(prefix="Classroom-")).resolve()
    source = home / "我的 技能/meeting-notes"
    shutil.copytree(kit / "source/examples/meeting-notes", source)
    project = home / "课程 项目"
    project.mkdir()
    marker = source / "SKILL.md"
    original = marker.read_bytes()
    with launch(kit, home) as api:
        assert not api("state")["catalog"]["items"]
        api("local", source=str(source))
        api("project", project=str(project))
        item = row(api, source)["id"]
        assert (
            api("read-skill", item=item, folder=True)["markdown"].encode() == original
        )
        assert api("read-skill-file", item=item, path="references/字段说明.md")["text"]
        assert api("study-case", item=item)
        print("Actual folder, markdown, references and study OK", flush=True)
        pair = install(api, source, project)
        one = install(api, source)
        marker.write_bytes(original + b"\nLive edit\n")
        assert all(
            (p / "SKILL.md").read_bytes().endswith(b"Live edit\n")
            for p in pair[1] + one[1]
        )
        marker.write_bytes(original)
        info = row(api, source)
        assert len(info["entries"]) == 3 and all(
            e["kind"] == "symlink" for e in info["entries"]
        )
        if WINDOWS:
            assert all(e.get("junction") for e in info["entries"])
        print("Global and project installation, live changes and reuse OK", flush=True)
        notes = dict(
            favorite=True,
            rating=4,
            note="周会整理",
            tags=["会议", "周报"],
            opinion="好用",
            stage="待学习",
        )
        api("personal-save", item=item, changes=notes, revision=0)
        add_logs(home, source)
        assert not row(api, source).get("usage")
        for _ in range(2):
            api(
                "usage-refresh",
                agents=["codex", "claude-code", "workbuddy", "antigravity"],
                consent=True,
            )
            usage = row(api, source)["usage"]
            assert usage["uses"] == usage["weekUses"] == 4, usage
            assert usage["lastUsed"] and len(usage["agents"]) == 4
        print(
            "Four sources, 7 and 30 days, deduplication and last event OK", flush=True
        )
    with launch(kit, home, True, True) as api:
        sample = home / ".skillhub-practice/示例来源/meeting-notes"
        training = home / ".skillhub-practice/练习项目"
        api("local", source=str(sample))
        api("project", project=str(training))
        exercise = install(api, sample, training)
        assert not row(api, sample).get("personal")
    with launch(kit, home, True, True) as api:
        undo(api, exercise)
        assert (sample / "SKILL.md").is_file()
    with launch(kit, home, False, True) as api:
        saved = row(api, source)
        assert all(saved["personal"][k] == v for k, v in notes.items())
        assert saved["usage"]["uses"] == 4
        undo(api, one)
        undo(api, pair)
        assert not row(api, source)["entries"]
        assert marker.read_bytes() == original
        assert not any(
            b"classroom-private-argument" in p.read_bytes()
            for p in (home / ".local/share/skill-hub/personal").glob("*.sqlite3")
        )
    print(
        "PASS: notes persisted, isolated practice, five links undone, original unchanged"
    )
    print("ZIP", kit.name, flush=True)


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
