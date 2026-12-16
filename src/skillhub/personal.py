"""Private, workspace-local notes. Never put user content under a Skill or project."""


from . import fslinks
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import os
import sqlite3

OPINIONS = ("", "好用", "一般", "需要改造", "不推荐")
STAGES = ("", "待学习", "学习中", "已掌握", "准备改造")
FIELDS = {"note", "tags", "opinion", "stage", "example", "rating", "favorite"}


def database(root):
    # Separate workspace, ports and browsers do not change the key.
    folder = Path.home().resolve() / ".local/share/skill-hub/personal"
    scope = hashlib.sha256(os.fsencode(root.resolve())).hexdigest()
    path = folder / (scope + ".sqlite3")
    if path.resolve() != path or fslinks.is_link(path):
        raise ValueError("个人数据目录不能是软链接。")
    return path


@contextmanager
def connect(root, write=False):
    file = database(root)
    if not write and not file.is_file():
        yield None
        return
    if write:
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not file.exists():
            try:
                os.close(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            except FileExistsError:
                pass
    db = sqlite3.connect(
        file.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True, timeout=2
    )
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        if write:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS settings (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
        yield db
        if write:
            db.commit()
    finally:
        db.close()


def validate(values):
    if not isinstance(values, dict) or not values or not set(values).issubset(FIELDS):
        raise ValueError("请核对笔记字段。")
    result = dict(values)
    for field, limit in [("note", 4000), ("example", 1600)]:
        v = values.get(field, "")
        if not isinstance(v, str) or len(v) > limit or "\x00" in v:
            raise ValueError(f"文字格式不正确或超过 {limit} 字。")
    if (
        type(values.get("favorite", False)) is not bool
        or type(values.get("rating", 0)) is not int
        or not 0 <= values.get("rating", 0) <= 5
    ):
        raise ValueError("请核对收藏和星级。")
    if (
        values.get("opinion", "") not in OPINIONS
        or values.get("stage", "") not in STAGES
    ):
        raise ValueError("请从列表中选择感受和学习状态。")
    if "tags" in values:
        tags = values["tags"]
        if not isinstance(tags, list):
            raise ValueError("标签格式不正确。")
        unique = {}
        for text in tags:
            if (
                not isinstance(text, str)
                or not text.strip()
                or len(text.strip()) > 24
                or any(ord(c) < 32 or c in "，,、" for c in text)
            ):
                raise ValueError("每个标签限 1 到 24 字，用逗号分开。")
            unique.setdefault(text.strip().casefold(), text.strip())
        if len(unique) > 12:
            raise ValueError("每份 Skill 最多保存 12 个标签。")
        result["tags"] = list(unique.values())
    return result


def save(root, items, data):
    key = data.get("item")
    if not any(row["id"] == key for row in items):
        raise ValueError("找不到这份原件，请刷新列表。")
    changes = validate(data.get("changes"))
    try:
        with connect(root, True) as db:
            row = db.execute("SELECT value FROM notes WHERE id=?", (key,)).fetchone()
            before = json.loads(row[0]) if row else {}
            rev = before.get("revision", 0)
            if type(data.get("revision")) is not int or rev != data["revision"]:
                raise ValueError(
                    "这份笔记已在其他窗口修改。请先复制草稿，刷新后再保存。"
                )
            updated = {**before, **changes, "revision": rev + 1}
            db.execute(
                "INSERT OR REPLACE INTO notes VALUES (?,?)", (key, json.dumps(updated))
            )
    except (OSError, sqlite3.Error) as exc:
        raise ValueError("未保存，请检查个人数据目录和权限。") from exc
    return {"item": key, "personal": updated}


def attach(root, state):
    items = state["catalog"]["items"]
    try:
        with connect(root) as db:
            if db is None:
                return
            values = dict(db.execute("SELECT id,value FROM notes"))
            for item in items:
                if item["id"] in values:
                    item["personal"] = json.loads(values[item["id"]])
            from .usage import summary

            report = summary(db, items)
            if report:
                state["activity"] = report["activity"]
                for item in items:
                    if item["id"] in report["usage"]:
                        item["usage"] = report["usage"][item["id"]]
    except (sqlite3.Error, ValueError, OSError, RuntimeError):
        state["personalError"] = (
            "个人数据暂时不可读，已保留原始文件。请检查权限或备份。"
        )
