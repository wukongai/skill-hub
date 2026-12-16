"""Version evidence. Local reads by default; remote comparisons are opt-in."""


from . import fslinks
import hashlib
import io
import json
import os
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

FILES = ("SKILL.md", "skill.contract.yaml")
LIMIT = 524288


def declaration(name, data):
    text = data.decode("utf8", errors="replace")
    if name == "SKILL.md":
        parts = text.replace("\r\n", "\n").split("\n---", 1)
        if not text.startswith(("---\n", "---\r\n")) or len(parts) != 2:
            return None
        text = parts[0][3:]
    try:
        info = yaml.load(text, Loader=yaml.BaseLoader)
    except (yaml.YAMLError, RecursionError):
        return None
    if not isinstance(info, dict):
        return None
    meta = info.get("metadata")
    value = info.get("version") or (
        meta.get("version") if isinstance(meta, dict) else None
    )
    if isinstance(value, str) and 0 < len(value.strip()) < 72 and value.isprintable():
        return value.strip()
    return None


def describe(parts):
    result = {"value": None, "file": None, "digest": None, "change": "unknown"}
    if not parts.get("SKILL.md"):
        return result
    digest = hashlib.sha256()
    for name in FILES:
        if name not in parts:
            continue
        data = parts[name]
        digest.update(name.encode() + hashlib.sha256(data).digest())
        value = declaration(name, data)
        if value and not result["value"]:
            result.update(value=value, file=name)
        elif value and value != result["value"]:
            result["other"] = value
    result["digest"] = digest.hexdigest()
    return result


def local(source):
    parts = {}
    try:
        for name in FILES:
            path = Path(source) / name
            if fslinks.is_link(path):
                return describe({})
            if not path.is_file():
                continue
            with path.open("rb") as stream:
                data = stream.read(LIMIT + 1)
            if len(data) > LIMIT:
                return describe({})
            parts[name] = data
    except OSError:
        return describe({})
    return describe(parts)


def history_dir(root):
    return root / ".skillhub" / "versions"


def recent(root, item):
    folder = history_dir(root)
    records = []
    try:
        if not folder.is_dir() or folder.resolve() != folder:
            return records
        files = sorted(folder.glob(item["id"] + "-*.json"), reverse=True)
    except (OSError, RuntimeError):
        return records
    for p in files:
        try:
            if fslinks.is_link(p) or not p.is_file() or p.stat().st_size > 2048:
                continue
            record = json.loads(p.read_text())
            if not isinstance(record, dict) or not isinstance(record.get("time"), str):
                continue
            stamp = datetime.fromisoformat(record["time"])
            if not isinstance(record.get("digest"), str) or len(record["digest"]) != 64:
                continue
            if record.get("value") is not None and not isinstance(record["value"], str):
                continue
            records.append(
                dict(
                    value=record.get("value"),
                    digest=record["digest"],
                    time=stamp.isoformat(),
                )
            )
            if len(records) == 5:
                break
        except (OSError, ValueError, RecursionError):
            continue
    return records


def enrich(root, item):
    now = local(item["source"])
    now["records"] = recent(root, item)
    if now["records"] and now["digest"]:
        before = now["records"][0]
        now["previous"] = before
        now["change"] = (
            "same"
            if now["digest"] == before["digest"]
            else "version"
            if now["value"] != before["value"]
            else "content"
        )
    item["version"] = now


def remember(root, item, digest):
    current = local(item["source"])
    if not digest or digest != current["digest"]:
        raise ValueError("来源已变化或无法完整读取。请刷新后核对。")
    folder = history_dir(root)
    if folder.resolve() != folder:
        raise ValueError("版本记录目录不可为链接。")
    folder.mkdir(exist_ok=True, parents=True, mode=0o700)
    stamp = datetime.now(timezone.utc)
    filename = item["id"] + "-" + stamp.strftime("%Y%m%d%H%M%S%f") + ".json"
    record = dict(
        value=current["value"], digest=current["digest"], time=stamp.isoformat()
    )
    with (folder / filename).open("x", encoding="utf-8") as stream:
        json.dump(record, stream)
    return {"baseline": record}


def git_history(source):
    """Only read committed versions of the two named files. Never fetch or run hooks."""
    src = Path(source)
    repo = next((p for p in (src, *src.parents) if (p / ".git").exists()), None)
    if not repo:
        return []
    rel = src.relative_to(repo)
    paths = [(rel / name).as_posix() for name in FILES]

    def run(*argv):
        return subprocess.run(
            [
                "git",
                "--no-pager",
                "--no-optional-locks",
                "--literal-pathspecs",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.hooksPath=/dev/null",
                "-C",
                str(repo),
                *argv,
            ],
            env={
                "PATH": os.environ.get("PATH", os.defpath),
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=True,
        ).stdout

    try:
        lines = run(
            "log",
            "--no-ext-diff",
            "--no-textconv",
            "-n",
            "3",
            "--format=%H %cs",
            "--",
            *paths,
        )
        results = []
        for line in lines.decode().splitlines():
            sha, day = line.split()
            parts = {}
            for name, path in zip(FILES, paths):
                obj = sha + ":" + path
                try:
                    if int(run("cat-file", "-s", obj)) <= LIMIT:
                        parts[name] = run("cat-file", "blob", obj)
                except subprocess.CalledProcessError:
                    pass
            result = describe(parts)
            results.append(
                dict(
                    commit=sha[:9],
                    date=day,
                    value=result["value"],
                    digest=result["digest"],
                )
            )
        return results
    except (subprocess.SubprocessError, OSError, ValueError):
        return []


def upstream(item):
    from . import github

    if item["origin"] == "tencent":
        from . import discovery

        raw, rooted, folders = discovery.fetch_archive(item["listing"])
        if len(folders) != 1:
            raise ValueError("该来源现在有多个 Skill，请重新核对。")
        return discovery.contents(raw, rooted, folders[0])[2]
    if item["origin"] != "github":
        raise ValueError("仅支持通过工作台导入且有快照记录的公开 GitHub 来源。")
    raw = github.download(item["repository"])
    folder = item["folder"]
    if folder not in github.inspect_archive(raw):
        raise ValueError("上游目录已改变，请核对仓库。")
    parts = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        prefix = z.infolist()[0].filename.split("/")[0]
        for name in FILES:
            path = (Path(prefix) / folder / name).as_posix()
            if path in z.namelist():
                if z.getinfo(path).file_size > LIMIT:
                    raise ValueError("上游声明文件过大。")
                parts[name] = z.read(path)
    return describe(parts)
