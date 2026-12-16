"""Opt-in local evidence. Persist only anonymous IDs, timestamps and evidence kinds."""

from __future__ import annotations

from . import fslinks
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import hashlib
import json
import os
import re
import sqlite3
import stat
import time

from . import personal

AGENTS = ("codex", "claude-code", "workbuddy", "antigravity")
DAY = 86400
LIMIT = 192 * 1024 * 1024
MAX_LINE = 768 * 1024


def stamp(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value if value < 100000000000 else value / 1000)
    if isinstance(value, str):
        if value.isdigit():
            return stamp(int(value))
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    raise ValueError("缺少时间")


def local_day(ts):
    return datetime.fromtimestamp(ts).date().isoformat()


def digest(key):
    return hashlib.sha256(str(key).encode()).hexdigest()


def path_key(value):
    return os.path.normcase(os.path.normpath(value))


def normalized(value):
    return value.strip().casefold() if isinstance(value, str) else ""


class Evidence:
    def __init__(self, items, agent, now):
        self.agent = agent
        self.home = Path.home().resolve()
        self.now = now
        self.paths = defaultdict(set)
        self.names = defaultdict(set)
        self.events = set()
        self.report = dict(files=0, skipped=0, unmatched=0, limited=False)
        self.remaining = LIMIT
        for item in items:
            key = item["id"]
            self.paths[path_key(item["source"])].add(key)
            for entry in item["entries"]:
                if agent not in (entry["agent"], *entry.get("shared", [])):
                    continue
                self.paths[path_key(entry["path"])].add(key)
                for name in [
                    item["name"],
                    Path(item["source"]).name,
                    Path(entry["path"]).name,
                    *item.get("keys", []),
                ]:
                    if normalized(name):
                        self.names[normalized(name)].add(key)

    def record(self, ts, uid, kind, *, name="", path=""):
        when = stamp(ts)
        if when > self.now or when <= self.now - 30 * DAY or not uid:
            return
        if isinstance(path, str) and path.startswith('"'):
            path = json.loads(path)
        if path:
            if not isinstance(path, str) or os.path.normcase(os.path.basename(path)) != os.path.normcase("SKILL.md"):
                return
            if path.startswith("~/"):
                path = str(self.home / path[2:])
            if not os.path.isabs(path):
                return
            ids = self.paths.get(path_key(os.path.dirname(path)), set())
        elif normalized(name):
            ids = self.names.get(normalized(name), set())
        else:
            return
        if len(ids) != 1:
            self.report["unmatched"] += 1
            return
        self.events.add((next(iter(ids)), self.agent, kind, digest(uid), when))

    def safe(self, file):
        try:
            rel = file.relative_to(self.home)
            for q in [file, *list(file.parents)[: len(rel.parts) - 1]]:
                if fslinks.is_link(q):
                    return False
            return file.is_file()
        except (ValueError, OSError, RuntimeError):
            return False

    def logs(self, base, patterns):
        directory = self.home / base
        if not directory.is_dir() or directory.resolve() != directory:
            return
        paths = []

        # Fixed path components only. Never follow a user-supplied directory link.
        def walk(root, parts):
            import fnmatch

            try:
                for path in root.iterdir():
                    if (
                        not fnmatch.fnmatchcase(path.name, parts[0])
                        or fslinks.is_link(path)
                    ):
                        continue
                    if len(parts) > 1:
                        if path.is_dir():
                            walk(path, parts[1:])
                    elif path.is_file():
                        modified = path.stat().st_mtime
                        if modified > self.now - 31 * DAY:
                            paths.append((modified, path))
            except OSError:
                self.report["skipped"] += 1

        for pattern in patterns:
            walk(directory, pattern.split("/"))
        for _, path in sorted(paths, reverse=True):
            if self.remaining <= 0:
                self.report["limited"] = True
                break
            if not self.safe(path):
                continue
            try:
                with os.fdopen(
                    os.open(
                        path,
                        os.O_RDONLY
                        | getattr(os, "O_NOFOLLOW", 0)
                        | getattr(os, "O_NONBLOCK", 0),
                    ),
                    "rb",
                ) as f:
                    info = os.fstat(f.fileno())
                    if not stat.S_ISREG(info.st_mode):
                        continue
                    if info.st_size > self.remaining:
                        self.report["limited"] = True
                        f.seek(-self.remaining, os.SEEK_END)
                        f.readline(MAX_LINE)
                    self.report["files"] += 1
                    while self.remaining > 0:
                        raw = f.readline(MAX_LINE)
                        if not raw:
                            break
                        self.remaining -= len(raw)
                        if len(raw) == MAX_LINE and not raw.endswith(b"\n"):
                            while (
                                raw and not raw.endswith(b"\n") and self.remaining > 0
                            ):
                                raw = f.readline(MAX_LINE)
                                self.remaining -= len(raw)
                            self.report["limited"] = True
                            continue
                        if b"skill" not in raw.lower() and b"read_file" not in raw:
                            continue
                        try:
                            row = json.loads(raw)
                            if isinstance(row, dict):
                                self.line(row, path)
                        except (
                            TypeError,
                            ValueError,
                            KeyError,
                            AttributeError,
                            OverflowError,
                            OSError,
                            RecursionError,
                        ):
                            self.report["skipped"] += 1
            except OSError:
                self.report["skipped"] += 1

    def line(self, row, file):
        at = row.get("timestamp")
        k = row.get("type")
        agent = self.agent
        if agent == "workbuddy":
            if (
                k != "function_call"
                or row.get("name") != "Skill"
                or not row.get("callId")
            ):
                return
            args = row["arguments"]
            if isinstance(args, str):
                args = json.loads(args)
            self.record(
                at,
                (row.get("sessionId") or file.stem, row["callId"]),
                "call",
                name=args.get("skill"),
            )
        elif agent == "claude-code":
            if k != "assistant" or row.get("isApiErrorMessage"):
                return
            for block in row.get("message", {}).get("content") or []:
                if (
                    not isinstance(block, dict)
                    or block.get("type") != "tool_use"
                    or block.get("name") != "Skill"
                ):
                    continue
                if block.get("id"):
                    self.record(
                        at,
                        (row.get("sessionId") or file.stem, block["id"]),
                        "call",
                        name=block.get("input", {}).get("skill"),
                    )
        elif agent == "antigravity":
            if (
                k != "PLANNER_RESPONSE"
                or row.get("source") != "MODEL"
                or row.get("status") != "DONE"
            ):
                return
            for tool in row.get("tool_calls") or []:
                args = tool.get("args", {})
                uid = (file.parents[2].name, row["step_index"])
                if tool.get("name") in ("read_file", "view_file"):
                    self.record(
                        row["created_at"],
                        uid,
                        "read",
                        path=args.get("Path") or args.get("AbsolutePath"),
                    )
                elif tool.get("name") in (
                    "activate_skill",
                    "use_skill",
                    "invoke_skill",
                ):
                    self.record(
                        row["created_at"],
                        uid,
                        "call",
                        name=args.get("name") or args.get("skill"),
                    )
        elif agent == "codex":
            payload = row.get("payload") or {}
            if k == "event_msg" and payload.get("type") in (
                "skill_invocation",
                "skill_activated",
            ):
                self.record(
                    at,
                    (
                        payload.get("conversation_id") or file.stem,
                        payload.get("turn_id") or at,
                    ),
                    "call",
                    name=payload.get("skill_name"),
                    path=payload.get("path") or "",
                )
            elif (
                k == "response_item"
                and payload.get("type") == "message"
                and payload.get("role") == "user"
            ):
                for part in payload.get("content") or []:
                    if not isinstance(part, dict) or part.get("type") != "input_text":
                        continue
                    # An injected skill has its own envelope. Ordinary prompts mentioning a name do not qualify.
                    text = part.get("text") or ""
                    m = re.match(
                        r"^<skill>\s*<name>[^<>]+</name>\s*<path>([^<>\n]+[\\/]SKILL\.md)</path>",
                        text,
                    )
                    if m and text.strip().endswith("</skill>"):
                        self.record(at, (file.stem, at), "read", path=m[1])

    def workbuddy_days(self):
        file = self.home / ".workbuddy/usage-log.json"
        if not self.safe(file):
            return
        if file.stat().st_size > 8 * 1024 * 1024:
            self.report["limited"] = True
            return
        with os.fdopen(
            os.open(file, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)), "rb"
        ) as inp:
            skills = json.load(inp).get("skills", {})
        self.report["files"] += 1
        if not isinstance(skills, dict):
            return
        for s in skills.values():
            if not isinstance(s, dict) or s.get("type") != "skill":
                continue
            for day in s.get("recentDates") or []:
                if isinstance(day, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", day):
                    self.record(day, day, "day", name=s.get("id"))

    def codex_index(self):
        base = self.home / ".codex"
        if not base.is_dir() or fslinks.is_link(base):
            return False
        files = sorted(
            (f for f in base.glob("thread_history_*.sqlite") if self.safe(f)),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )
        if not files:
            return False
        file = files[0]
        db = sqlite3.connect(file.as_uri() + "?mode=ro", uri=True, timeout=0.35)
        try:
            deadline = time.monotonic() + 10
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            if not db.execute(
                "select 1 from sqlite_master where type='table' and name='thread_items'"
            ).fetchone():
                return False
            self.report["files"] += 1
            # Project only structured command actions. Output, conversation and prompts are never returned.
            query = """SELECT thread_id,turn_id,created_at_ms,
                CASE WHEN length(item_json)<1500000 AND json_valid(item_json)
                     THEN json_extract(item_json,'$.commandActions') END
                FROM thread_items WHERE item_type='commandExecution' AND created_at_ms>?
                AND CASE WHEN json_valid(item_json) THEN json_extract(item_json,'$.exitCode') END=0
                ORDER BY rowid DESC LIMIT 12001"""
            for num, (thread, turn, at, actions) in enumerate(
                db.execute(query, ((self.now - 30 * DAY) * 1000,))
            ):
                if num == 12000:
                    self.report["limited"] = True
                    break
                if not actions or "SKILL.md" not in actions:
                    continue
                for action in json.loads(actions):
                    if isinstance(action, dict) and action.get("type") == "read":
                        self.record(
                            at, (thread, turn or at), "read", path=action.get("path")
                        )
            return True
        except sqlite3.Error:
            self.report["skipped"] += 1
            return False
        finally:
            db.close()

    def signals(self):
        from contextlib import closing
        from .usage_receiver import signal_file

        file = signal_file()
        self.report["receiver"] = self.safe(file.parent / "active")
        if self.report["receiver"]:
            self.report["since"] = int((file.parent / "active").stat().st_mtime)
        if not self.safe(file):
            return
        hashed_names = {digest(name): items for name, items in self.names.items()}
        with closing(
            sqlite3.connect(file.as_uri() + "?mode=ro", uri=True, timeout=0.6)
        ) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            rows = db.execute(
                "SELECT skill,uid,at FROM signals WHERE agent=? AND at>? AND at<=? ORDER BY at DESC LIMIT 50001",
                (self.agent, self.now - 30 * DAY, self.now),
            )
            for n, (name, uid, at) in enumerate(rows):
                if n == 0:
                    self.report["received"] = True
                    self.report["files"] += 1
                if n == 50000:
                    self.report["limited"] = True
                    break
                ids = hashed_names.get(name, set())
                if len(ids) != 1:
                    self.report["unmatched"] += 1
                    continue
                self.events.add((next(iter(ids)), self.agent, "call", uid, at))

    def collect(self):
        if self.agent in ("codex", "claude-code"):
            try:
                self.signals()
            except (OSError, RuntimeError, ValueError, sqlite3.Error):
                self.report["skipped"] += 1
        try:
            if self.agent == "workbuddy":
                self.logs(".workbuddy/projects", ["*/*.jsonl", "*/*/subagents/*.jsonl"])
                self.workbuddy_days()
            elif self.agent == "claude-code":
                self.logs(".claude/projects", ["*/*.jsonl", "*/*/subagents/*.jsonl"])
            elif self.agent == "antigravity":
                for base in (
                    ".gemini/antigravity/brain",
                    ".gemini/antigravity-cli/brain",
                ):
                    self.logs(base, ["*/.system_generated/logs/transcript.jsonl"])
            else:
                indexed = self.codex_index()
                if not indexed or (self.home / ".codex/sessions").is_dir():
                    self.logs(".codex/sessions", ["*/*/*/rollout-*.jsonl"])
                if (self.home / ".codex/sessions").exists():
                    # Older compressed rollouts are outside this reader's coverage.
                    self.report["uncompressedOnly"] = True
        except (
            OSError,
            ValueError,
            sqlite3.Error,
            KeyError,
            TypeError,
            RuntimeError,
            OverflowError,
        ):
            self.report["skipped"] += 1
        return self


def configure(root, items, data):
    agents = data.get("agents")
    if (
        not isinstance(agents, list)
        or any(a not in AGENTS for a in agents)
        or len(agents) != len(set(agents))
        or data.get("consent") is not True
    ):
        raise ValueError("请确认要读取的本机 Agent 范围。")
    now = int(time.time())
    sources = {}
    collected = []
    for a in agents:
        scan = Evidence(items, a, now).collect()
        sources[a] = scan.report
        collected.extend(scan.events)
    conf = {"sources": sources, "at": now}
    try:
        with personal.connect(root, True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS events (
              item TEXT NOT NULL, agent TEXT NOT NULL, kind TEXT NOT NULL, fingerprint TEXT NOT NULL,
              moment INTEGER NOT NULL, PRIMARY KEY(item,agent,kind,fingerprint))""")
            db.execute("DELETE FROM events WHERE moment<=?", (now - 30 * DAY,))
            for a in AGENTS:
                if a not in agents:
                    db.execute("DELETE FROM events WHERE agent=?", (a,))
            db.executemany(
                """INSERT INTO events VALUES(?,?,?,?,?)
                ON CONFLICT(item,agent,kind,fingerprint) DO UPDATE SET moment=MAX(moment,excluded.moment)""",
                collected,
            )
            db.execute(
                "INSERT OR REPLACE INTO settings VALUES ('activity',?)",
                (json.dumps(conf),),
            )
            return summary(db, items)
    except (sqlite3.Error, OSError) as exc:
        raise ValueError("统计暂未保存，请检查本机个人目录。") from exc


def blank():
    return dict(
        uses=0,
        weekUses=0,
        calls=0,
        week=0,
        last=0,
        reads=0,
        weekReads=0,
        lastRead=0,
        days=0,
        weekDays=0,
        lastDay="",
        lastUsed=0,
        lastKind="",
        lastAgent="",
    )


def summary(db, items):
    raw = db.execute("SELECT value FROM settings WHERE id='activity'").fetchone()
    if not raw:
        return {}
    info = json.loads(raw[0])
    sources = info["sources"]
    known = {s["id"] for s in items}
    by_id = {}
    now = int(time.time())
    # Include today and the preceding local dates, including across DST changes.
    today = datetime.fromtimestamp(now).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    week_start = int((today - timedelta(days=6)).timestamp())
    month_start = int((today - timedelta(days=29)).timestamp())
    # Count a date once, even when one invocation also generated multiple reads.
    dates = defaultdict(set)
    recent_dates = defaultdict(set)
    priority = {"": 0, "day": 1, "read": 2, "call": 3}
    info["total"] = blank()
    for source in sources.values():
        source.update(blank())
    # A single turn/step may produce both a call and a read. Its latest
    # observation determines the usage date, even across a window boundary.
    events = db.execute(
        """SELECT item, agent, MAX(moment),
                  MAX(CASE WHEN kind='call' THEN moment END),
                  MAX(CASE WHEN kind='read' THEN moment END)
             FROM events
            WHERE moment>=? AND moment<=? AND kind IN ('call','read','day')
            GROUP BY item, agent, fingerprint""",
        (month_start, now),
    )
    for key, agent, ts, called, read in events:
        if key not in known or agent not in sources:
            continue
        kind = "call" if ts == called else "read" if ts == read else "day"
        if key not in by_id:
            by_id[key] = dict(agents={}, **blank())
        item = by_id[key]
        if agent not in item["agents"]:
            item["agents"][agent] = blank()
        recent = ts >= week_start
        day = local_day(ts)
        for totals in (item, item["agents"][agent], sources[agent], info["total"]):
            # A date alone establishes activity, not an occurrence count.
            if kind != "day":
                totals["uses"] += 1
                totals["weekUses"] += int(recent)
            if called is not None:
                totals["calls"] += 1
                totals["week"] += int(called >= week_start)
                totals["last"] = max(totals["last"], called)
            if read is not None:
                totals["reads"] += 1
                totals["weekReads"] += int(read >= week_start)
                totals["lastRead"] = max(totals["lastRead"], read)
            dates[id(totals)].add(day)
            totals["days"] = len(dates[id(totals)])
            if recent:
                recent_dates[id(totals)].add(day)
                totals["weekDays"] = len(recent_dates[id(totals)])
            # Prefer the more precise signal when timestamps coincide.
            if (ts, priority[kind], agent) > (
                totals["lastUsed"],
                priority[totals["lastKind"]],
                totals["lastAgent"],
            ):
                totals.update(lastUsed=ts, lastDay=day, lastKind=kind, lastAgent=agent)
    return dict(activity=info, usage=by_id)
