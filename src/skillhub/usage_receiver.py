"""Opt-in, per-user Skill signals. Standalone for the Claude hook and Codex exporter.

Only a timestamp, provider and two hashes survive filtering. Never log payloads.
"""

from contextlib import closing
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sqlite3
import ssl
import sys
import time


def directory():
    folder = Path.home().resolve() / ".local/share/skill-hub/receiver"
    if folder.resolve() != folder:
        raise ValueError("本机事件目录不能是软链接")
    return folder


def signal_file():
    return directory() / "signals.sqlite3"


def hashed(text):
    return hashlib.sha256(str(text).encode()).hexdigest()


def save(provider, name, session, action, at):
    if any(
        not isinstance(v, str) or not v.strip() or len(v) > 512
        for v in (name, session, action)
    ):
        return
    if not time.time() - 30 * 86400 < at <= time.time() + 60:
        return
    path = signal_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except FileExistsError:
            pass
    if path.is_symlink() or not path.is_file() or os.name == 'nt' or path.stat().st_uid != os.getuid():
        return
    with (
        closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=1)) as db,
        db,
    ):
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("""CREATE TABLE IF NOT EXISTS signals (
            agent TEXT NOT NULL, skill TEXT NOT NULL, uid TEXT NOT NULL,
            at INTEGER NOT NULL, PRIMARY KEY(agent,skill,uid))""")
        db.execute("DELETE FROM signals WHERE at<=?", (int(time.time()) - 30 * 86400,))
        db.execute(
            "INSERT OR IGNORE INTO signals VALUES(?,?,?,?)",
            (
                provider,
                hashed(name.strip().casefold()),
                hashed((session, action)),
                int(at),
            ),
        )


def claude(row):
    if row.get("hook_event_name") == "PostToolUse" and row.get("tool_name") == "Skill":
        save(
            "claude-code",
            row.get("tool_input", {}).get("skill"),
            row.get("session_id"),
            row.get("tool_use_id"),
            int(time.time()),
        )


def codex(payload):
    for stream in payload.get("resourceLogs", ()):
        for log in stream.get("scopeLogs", ()):
            for record in log.get("logRecords", ()):
                fields = {
                    a.get("key"): a.get("value", {}).get("stringValue")
                    for a in record.get("attributes", ())
                }
                name = (
                    fields.get("event.name")
                    or record.get("eventName")
                    or record.get("body", {}).get("stringValue")
                )
                if name != "codex.skill_invocation":
                    continue
                when = (
                    int(record.get("timeUnixNano") or 0)
                    or int(record.get("observedTimeUnixNano") or 0)
                ) // 10**9
                save(
                    "codex",
                    fields.get("skill.name"),
                    fields.get("conversation.id"),
                    fields.get("turn.id"),
                    when,
                )


class Receiver(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def finish_request(self, code):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def do_POST(self):
        if (
            self.path != "/v1/logs"
            or self.headers.get("Host") != "127.0.0.1:" + str(self.server.server_port)
            or self.headers.get("Origin")
            or not hmac.compare_digest(
                self.headers.get("X-Skill-Hub-Local", "").encode(), self.server.key
            )
        ):
            return self.finish_request(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if (
                not 0 < size <= 8 * 1024 * 1024
                or self.headers.get_content_type() != "application/json"
            ):
                return self.finish_request(400)
            codex(json.loads(self.rfile.read(size)))
        except (
            TypeError,
            ValueError,
            OSError,
            sqlite3.Error,
            RecursionError,
            KeyError,
            AttributeError,
            OverflowError,
        ):
            return self.finish_request(400)
        self.finish_request(200)


class LocalServer(HTTPServer):
    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(3)
        try:
            return self.context.wrap_socket(conn, server_side=True), addr
        except Exception:
            conn.close()
            raise

    def handle_error(self, *args):
        pass


def serve():
    settings = json.loads((directory() / "local.json").read_text())
    with LocalServer(("127.0.0.1", settings["port"]), Receiver) as server:
        server.key = settings["key"].encode()
        server.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.context.load_cert_chain(
            directory() / "server.pem", directory() / "server.key"
        )
        server.serve_forever()


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["serve"]:
        serve()
    elif sys.argv[1:] == ["claude"]:
        try:
            raw = sys.stdin.buffer.read(1024 * 1024 + 1)
            if len(raw) <= 1024 * 1024:
                claude(json.loads(raw))
        except Exception:
            # Receiving a signal must never disrupt a Claude Code session.
            pass
