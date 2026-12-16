"""Constrained local folder reader for catalogued Skills. No content execution."""

from contextlib import contextmanager
from itertools import islice
import os
from pathlib import Path
import re
import stat

from .versions import LIMIT

MAX_ENTRIES = 3000
MAX_DEPTH = 24
_PRIVATE = re.compile(
    r"(?:^|[._-])(?:secrets?|credentials?|passwords?|tokens?|cookies?|private[-_]?key|api[-_]?key|id_rsa|id_ed25519)(?:[._-]|$)"
    r"|\.(?:pem|pfx|p12|key|kdbx|jks)$",
    re.I,
)
_SKIP = {"node_modules", "__pycache__", "venv"}
_BINARY = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".pdf",
    ".mp3",
    ".mp4",
    ".zip",
    ".gz",
    ".7z",
    ".tar",
    ".pyc",
    ".woff",
    ".woff2",
    ".exe",
    ".dylib",
    ".so",
}
_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)


def excluded(name):
    return (
        name.startswith(".")
        or name in _SKIP
        or _PRIVATE.search(name)
        or "\\" in name
        or not name.isprintable()
    )


@contextmanager
def directory(source, parts=()):
    root = Path(source)
    if (
        not root.is_absolute()
        or root.resolve(strict=True) != root
        or not hasattr(os, "O_NOFOLLOW")
    ):
        raise ValueError("原件目录不可用，请刷新后重试。")
    # Hold a directory descriptor at every hop. Never follow an exchanged parent.
    fd = os.open(root.anchor, _DIR)
    try:
        for name in (*root.parts[1:], *parts):
            previous, fd = fd, os.open(name, _DIR, dir_fd=fd)
            os.close(previous)
        yield fd
    finally:
        os.close(fd)


def restriction(name, info):
    if stat.S_ISLNK(info.st_mode):
        return "软链接，未跟随"
    if not stat.S_ISREG(info.st_mode):
        return "特殊文件"
    if info.st_nlink != 1:
        return "硬链接，未读取"
    if info.st_size > LIMIT:
        return "文件超过 512 KB"
    if Path(name).suffix.lower() in _BINARY:
        return "仅支持文本预览"
    return ""


def read(source, path):
    parts = path.split("/") if isinstance(path, str) else []
    if not parts or len(parts) > MAX_DEPTH or any(not p or excluded(p) for p in parts):
        raise ValueError("请选择文件树中的普通文本文件。")
    name = parts[-1]
    try:
        with directory(source, parts[:-1]) as fd:
            reason = restriction(name, os.stat(name, dir_fd=fd, follow_symlinks=False))
            if reason:
                raise ValueError(reason)
            flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
            with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as f:
                reason = restriction(name, os.fstat(f.fileno()))
                if reason:
                    raise ValueError(reason)
                data = f.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("文件超过 512 KB，请打开原件目录查看。")
        if b"\x00" in data:
            raise ValueError("仅支持 UTF-8 文本预览。")
        return data.decode("utf-8")
    except UnicodeError:
        raise ValueError("仅支持 UTF-8 文本预览。") from None
    except (OSError, RuntimeError):
        raise ValueError("文件已移动或不可读取，请刷新后重试。") from None


def outline(source):
    files = []
    omitted = 0
    truncated = False
    budget = MAX_ENTRIES

    def visit(fd, parents):
        nonlocal omitted, budget, truncated
        with os.scandir(fd) as entries:
            names = [e.name for e in islice(entries, budget + 1)]
        if len(names) > budget:
            truncated = True
            names = names[:budget]
        budget -= len(names)
        for name in sorted(names, key=lambda n: (n != "SKILL.md", n.casefold())):
            if excluded(name):
                omitted += 1
                continue
            parts = (*parents, name)
            item = {"path": "/".join(parts), "kind": "file"}
            files.append(item)
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    item["kind"] = "folder"
                    if len(parts) >= MAX_DEPTH or not budget:
                        item["reason"] = "已达浏览上限"
                        truncated = True
                        continue
                    child = os.open(name, _DIR, dir_fd=fd)
                    try:
                        visit(child, parts)
                    finally:
                        os.close(child)
                else:
                    reason = restriction(name, info)
                    if reason:
                        item["reason"] = reason
                    item["size"] = info.st_size
            except OSError:
                item["reason"] = "无法读取"

    with directory(source) as fd:
        visit(fd, ())
    return {"files": files, "omitted": omitted, "truncated": truncated}


def browse(source):
    result = outline(source)
    try:
        result["markdown"] = read(source, "SKILL.md")
    except ValueError as exc:
        result["unavailable"] = str(exc)
    return result
