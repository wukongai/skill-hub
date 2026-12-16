"""Read the training publisher's catalog. No learner settings or write endpoints."""

import base64
import hashlib
import json
from pathlib import Path
import re

from . import discovery

PUBLISHER = "wukongai"
HUB = PUBLISHER + "/skill-hub"
REPOS = "https://api.github.com/repos/"
REMOTE = "catalog/skills.json"
BUNDLED = Path(__file__).parent / "defaults" / "camp.json"
LIMIT = 65536


def cards(raw):
    if len(raw) > LIMIT:
        raise ValueError("训练营目录过大。")
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("训练营目录格式无效。") from exc
    if (
        not isinstance(doc, dict)
        or doc.get("format") != "skill-hub-camp-v1"
        or not isinstance(doc.get("items"), list)
        or len(doc["items"]) > 80
    ):
        raise ValueError("训练营目录格式或数量不正确。")
    rows = {}
    for entry in doc["items"]:
        if (
            not isinstance(entry, dict)
            or set(entry) != {"repo", "folder", "description"}
            or not all(isinstance(x, str) for x in entry.values())
        ):
            raise ValueError("训练营条目格式无效。")
        repo, folder, desc = (
            entry["repo"],
            entry["folder"],
            entry["description"].strip(),
        )
        if (
            not re.fullmatch(PUBLISHER + "/" + discovery.SLUG, repo)
            or repo.endswith(".git")
            or not desc
            or len(desc) > 240
            or not desc.isprintable()
            or len(folder) > 240
            or (
                folder != "."
                and not all(re.fullmatch(discovery.SLUG, x) for x in folder.split("/"))
            )
        ):
            raise ValueError("请核对训练营条目的发布者、目录和说明。")
        identity = (repo.casefold(), folder)
        if identity in rows:
            raise ValueError("训练营目录包含重复来源。")
        name = repo.split("/")[-1] if folder == "." else folder.split("/")[-1]
        rows[identity] = dict(
            discovery.card(discovery.GH + repo, name, desc), folder=folder
        )
    return list(rows.values())


SHOWCASE = "catalog/showcase.json"
SHOWCASE_FORMAT = "skill-hub-showcase-v1"
SUBMISSION_FORMAT = "skill-hub-submission-v1"
DRAFT_FIELDS = {"url", "folder", "author", "description"}


def public_text(value, limit, label):
    if (
        not isinstance(value, str)
        or not value.isprintable()
        or not 1 <= len(value.strip()) <= limit
    ):
        raise ValueError(f"请填写{label}，限 1 至 {limit} 个可显示字符。")
    return value.strip()


def submission(data):
    """Normalize a local hand-off. No publication, personal settings or network access."""
    if not isinstance(data, dict) or set(data) != DRAFT_FIELDS:
        raise ValueError("投稿只需公开链接、目录、署名和作品简介。")
    link, provider, repo, slug, hint = discovery.source(data["url"])
    folder = data["folder"]
    if not isinstance(folder, str):
        raise ValueError("请填写公开仓库中的相对目录。")
    folder = folder.strip()
    if provider == "github":
        if hint and folder and hint != folder:
            raise ValueError("链接与所填目录不一致，请核对 Skill 目录。")
        folder = hint or folder
        link = discovery.GH + repo
    if not folder:
        folder = "."
    if len(folder) > 240 or (
        folder != "."
        and not all(re.fullmatch(discovery.SLUG, part) for part in folder.split("/"))
    ):
        raise ValueError("目录请填仓库内含 SKILL.md 的相对路径，根目录可留空。")
    name = folder.split("/")[-1] if folder != "." else repo.rsplit("/", 1)[-1]
    if provider == "skills" and name != slug:
        raise ValueError("目录名称需要与 skills.sh 的 Skill 名称一致。")
    if provider == "tencent" and (not hint or folder != "."):
        raise ValueError("请使用含作者的腾讯 SkillHub 作品链接，目录留空。")
    return dict(
        section="community",
        url=link,
        folder=folder,
        author=public_text(data["author"], 64, "公开署名"),
        description=public_text(data["description"], 240, "作品简介"),
    )


def draft(data):
    return {"format": SUBMISSION_FORMAT, "item": submission(data)}


def showcase_cards(raw, official):
    """Only the publisher's second file may recommend or list other authors."""
    if len(raw) > LIMIT:
        raise ValueError("严选与共创目录过大。")
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("严选与共创目录无法解析。") from exc
    if (
        not isinstance(doc, dict)
        or set(doc) != {"format", "items"}
        or doc["format"] != SHOWCASE_FORMAT
        or not isinstance(doc["items"], list)
        or len(doc["items"]) > 80
    ):
        raise ValueError("严选与共创目录格式或数量不正确。")
    seen = {(row["origin"].casefold(), row["folder"]) for row in official}
    rows = []
    for item in doc["items"]:
        if not isinstance(item, dict) or item.get("section") not in (
            "curated",
            "community",
        ):
            raise ValueError("请选择讲师严选或学员共创。")
        entry = submission(
            {k: v for k, v in item.items() if k not in ("section", "reason")}
        )
        reason = ""
        if item["section"] == "curated" or "reason" in item:
            reason = public_text(item.get("reason"), 240, "讲师推荐理由")
        link, provider, repo, slug, _ = discovery.source(entry["url"])
        folder = entry["folder"]
        identity = ((repo or link).casefold(), folder)
        if identity in seen:
            raise ValueError("作品来源重复。推荐学员作品时，请为原条目填写推荐理由。")
        seen.add(identity)
        name = slug or (folder.split("/")[-1] if folder != "." else repo.split("/")[-1])
        row = discovery.card(link, name)
        row.update(
            folder=folder,
            description=entry["description"],
            author=entry["author"],
            reason=reason,
            section=item["section"],
        )
        rows.append(row)
    return rows


def tree(repo):
    response = discovery.read_json(REPOS + repo + "/git/trees/HEAD?recursive=1")
    entries = response.get("tree")
    if (
        response.get("truncated")
        or not isinstance(entries, list)
        or not all(
            isinstance(e, dict) and isinstance(e.get("path"), str) for e in entries
        )
    ):
        raise ValueError("未能取得完整的公开目录，请稍后重试。")
    return {e["path"]: e for e in entries}


def regular(entry):
    return entry.get("type") == "blob" and entry.get("mode") in ("100644", "100755")


def published(entry):
    sha = entry.get("sha")
    if (
        not regular(entry)
        or not isinstance(sha, str)
        or not re.fullmatch("[a-f0-9]{40}", sha)
    ):
        raise ValueError("训练营目录文件无效。")
    blob = discovery.read_json(REPOS + HUB + "/git/blobs/" + sha)
    encoded = blob.get("content")
    if (
        blob.get("encoding") != "base64"
        or not isinstance(encoded, str)
        or len(encoded) > 100000
    ):
        raise ValueError("训练营目录文件无法读取。")
    try:
        raw = base64.b64decode("".join(encoded.split()), validate=True)
    except ValueError as exc:
        raise ValueError("训练营目录文件无法解析。") from exc
    # Git's blob identifier binds the returned file to the tree we just read.
    if (
        hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()
        != sha
    ):
        raise ValueError("训练营目录校验失败。")
    return raw


def catalog(data):
    if set(data) != {"refresh"} or type(data["refresh"]) is not bool:
        raise ValueError("只支持读取训练营目录。")
    if not data["refresh"]:
        return dict(mode="bundled", items=cards(BUNDLED.read_bytes()), showcase=[])
    hub_tree = tree(HUB)
    if REMOTE in hub_tree:
        # The publisher can withdraw all entries with an explicit empty list.
        available = cards(published(hub_tree[REMOTE]))
        mode = "cloud"
    else:
        # Only verify explicitly named first-party material. Never add third-party
        # repositories from a tree or by scanning a learner's local files.
        repos = {HUB: hub_tree}
        available = []
        for item in cards(BUNDLED.read_bytes()):
            repo = item["origin"]
            if repo not in repos:
                repos[repo] = tree(repo)
            path = (Path(item["folder"]) / "SKILL.md").as_posix()
            if regular(repos[repo].get(path, {})):
                available.append(item)
        mode = "verified"
    # Resolve both files from the same Git tree. A malformed update never replaces
    # either collection in the UI, and removal of the second file withdraws it.
    showcase = (
        showcase_cards(published(hub_tree[SHOWCASE]), available)
        if SHOWCASE in hub_tree
        else []
    )
    return dict(mode=mode, items=available, showcase=showcase)
