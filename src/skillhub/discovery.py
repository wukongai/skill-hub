"""Opt-in public catalogs. Never execute a package or send a local inventory."""

import hashlib
import io
import json
import re
import ssl
import zipfile
from pathlib import Path
from urllib import error, parse, request

from . import github, library, versions
from .config import load_yaml

GH = "https://github.com/"
SH = "https://skills.sh/"
CN = "https://skillhub.cn/skills/"
API = "https://api.skillhub.cn/"
SLUG = r"[a-zA-Z0-9_][a-zA-Z0-9._-]{0,119}"
PROVIDERS = {"skills": "skills.sh", "github": "GitHub", "tencent": "腾讯 SkillHub"}
CDN = {
    "skillhub-1388575217.cos.accelerate.myqcloud.com",
    "skillhub-1388575217.cos.ap-guangzhou.myqcloud.com",
}
MAX_RESULTS = 12


def valid_cdn(url):
    try:
        u = parse.urlsplit(url)
        return (
            u.scheme == "https" and u.netloc in CDN and not u.fragment and bool(u.path)
        )
    except ValueError:
        return False


def fetch(url, *, archive=False):
    """Only the fixed Tencent download endpoint may redirect once to its named bucket."""
    u = parse.urlsplit(url)
    if u.scheme != "https" or u.netloc not in {
        "api.github.com",
        "api.skillhub.cn",
        "skills.sh",
    }:
        raise ValueError("不支持这个来源。")
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats()["x509_ca"] and Path("/etc/ssl/cert.pem").is_file():
        ctx.load_verify_locations(cafile="/etc/ssl/cert.pem")
    opener = request.build_opener(
        github.NoRedirect(), request.HTTPSHandler(context=ctx)
    )
    limit = github.MAX_DOWNLOAD if archive else 2 * 1024 * 1024
    for _ in range(2):
        try:
            req = request.Request(url, headers={"User-Agent": "Skill-Hub-Desktop/1.0"})
            with opener.open(req, timeout=18 if archive else 10) as response:
                data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError(
                    "下载超过 25 MB，请改用本地目录。"
                    if archive
                    else "返回结果过大，请缩小搜索范围。"
                )
            return data
        except error.HTTPError as exc:
            dest = exc.headers.get("Location", "")
            if (
                archive
                and url.startswith(API + "api/v1/download?")
                and exc.code in {301, 302, 303, 307, 308}
                and valid_cdn(dest)
            ):
                url = dest
                continue
            if exc.code in {429, 403}:
                raise ValueError("来源限制请求频率，请稍后再试或打开原站。") from exc
            raise ValueError("此来源暂时无法访问，请核对链接或稍后再试。") from exc
        except OSError as exc:
            raise ValueError("连接来源失败，请检查网络或换一个来源。") from exc
    raise ValueError("下载地址发生变化，请到原站核对。")


def read_json(url):
    try:
        body = json.loads(fetch(url))
    except (json.JSONDecodeError, UnicodeError, RecursionError) as exc:
        raise ValueError("返回格式有变化，请前往原站。") from exc
    if not isinstance(body, dict) or body.get("code", 0) != 0:
        raise ValueError("暂时无法取得列表，请尝试其他来源。")
    return body


def cn_download(slug):
    return fetch(
        API + "api/v1/download?" + parse.urlencode({"slug": slug}), archive=True
    )


def source(value):
    """Return canonical URL, provider, GitHub repo, specific skill slug, path hint."""
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 400
        or not value.isprintable()
    ):
        raise ValueError("请填写公开 Skill 链接。")
    value = value.strip().rstrip("/")
    if re.fullmatch(r"[\w-]+/[\w.-]+", value):
        value = GH + value
    if value.startswith("@"):
        value = CN + value[1:]
    m = re.fullmatch(
        r"https://(?:www\.)?skillhub\.cn/skills/(?:@?(" + SLUG + ")/)?(" + SLUG + ")",
        value,
    )
    if m:
        owner = m[1] or ""
        return CN + ((owner + "/") if owner else "") + m[2], "tencent", "", m[2], owner
    m = re.fullmatch(
        r"https://(?:www\.)?skills\.sh/([^/]+/[^/]+)/(" + SLUG + ")", value
    )
    if m:
        repo = github.repository(m[1])
        if repo.startswith("site/"):
            raise ValueError("该 Skill 由独立网站托管，请打开 skills.sh 原站查看。")
        return SH + repo + "/" + m[2], "skills", repo, m[2], ""
    m = re.fullmatch(
        r"https://github\.com/([^/]+/[^/]+)(?:/tree/(main|master|HEAD)/([a-zA-Z0-9_\-./]+))?",
        value,
    )
    if m:
        repo = github.repository(m[1])
        folder = m[3] or ""
        if folder and any(p in (".", "..", "") for p in folder.split("/")):
            raise ValueError("请检查仓库目录。")
        suffix = "/tree/" + m[2] + "/" + folder if folder else ""
        return GH + repo + suffix, "github", repo, "", folder
    raise ValueError(
        "支持 GitHub 公开仓库、skills.sh 的 GitHub 来源和 skillhub.cn/skills/ 链接。"
    )


def summary(value):
    if not isinstance(value, str):
        return ""
    if value.startswith("{"):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict) and isinstance(parsed.get("answer"), str):
                value = parsed["answer"]
        except (ValueError, RecursionError):
            pass
    return " ".join(value.split())[:240]


def card(url, title="", description="", count=None, version=""):
    link, provider, repo, slug, folder = source(url)
    return dict(
        url=link,
        provider=provider,
        name=summary(title)[:90] or slug or folder or repo,
        origin=("@" + folder + "/" + slug if folder else "默认来源 · " + slug)
        if provider == "tencent"
        else repo or slug,
        description=summary(description),
        count=count if type(count) is int and count >= 0 else None,
        version=summary(version)[:40],
    )


def tencent_url(row):
    """One public slug can identify different packages under different authors."""
    slug = row["slug"]
    if not isinstance(slug, str) or not re.fullmatch(SLUG, slug):
        raise ValueError("无效的公开名称。")
    ns = row.get("namespace")
    if ns is None:
        return CN + slug
    if not isinstance(ns, dict):
        raise ValueError("无法确认发布者。")
    author = ns.get("handle")
    if not isinstance(author, str) or not re.fullmatch(SLUG, author):
        raise ValueError("无法确认发布者。")
    if (
        ns.get("canonicalName", "@" + author + "/" + slug) != "@" + author + "/" + slug
        or ns.get("publicSlug", slug) != slug
    ):
        raise ValueError("来源标识不一致。")
    return CN + author + "/" + slug


def search(provider, query):
    if not isinstance(query, str) or provider not in PROVIDERS:
        raise ValueError("请选择来源并输入关键词。")
    q = query.strip()
    if not q or not q.isprintable():
        raise ValueError("请输入关键词或公开链接。")
    if "/" in q or "://" in q:
        return {"items": [card(q)], "direct": True}
    if len(q) > 90 or "\\" in q or q.startswith(("~", ".", "@")):
        raise ValueError("请用简短的公开关键词搜索。")
    if provider == "github":
        payload = read_json(
            "https://api.github.com/search/repositories?"
            + parse.urlencode(
                {"q": q + " skill in:name,description,topics", "per_page": MAX_RESULTS}
            )
        )
        rows = payload.get("items")
    elif provider == "skills":
        payload = read_json(
            SH + "api/search?" + parse.urlencode({"q": q, "limit": MAX_RESULTS})
        )
        rows = payload.get("skills")
    else:
        payload = read_json(
            API
            + "api/skills?"
            + parse.urlencode(
                {"keyword": q, "sortBy": "score", "pageSize": MAX_RESULTS}
            )
        )
        data = payload.get("data")
        rows = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("搜索服务返回格式变化，请打开原站。")
    items = {}
    for r in rows[:MAX_RESULTS]:
        if not isinstance(r, dict):
            continue
        try:
            if provider == "github":
                row = card(
                    GH + github.repository(r["full_name"]),
                    r.get("full_name"),
                    r.get("description"),
                    r.get("stargazers_count"),
                )
            elif provider == "skills":
                slug = r.get("skillId") or r.get("slug")
                row = card(
                    SH + github.repository(r["source"]) + "/" + slug,
                    r.get("name"),
                    r.get("description"),
                    r.get("installs"),
                )
            else:
                row = card(
                    tencent_url(r),
                    r.get("name"),
                    r.get("description_zh") or r.get("description"),
                    r.get("downloads"),
                    r.get("version"),
                )
        except (KeyError, ValueError, TypeError):
            continue
        items[row["url"]] = row
    return {
        "items": list(items.values()),
        "skipped": max(0, len(rows[:MAX_RESULTS]) - len(items)),
    }


def fetch_archive(url):
    link, provider, repo, slug, hint = source(url)
    rooted = True
    if repo:
        if hint:
            branch = link.split("/tree/", 1)[1].split("/", 1)[0]
            if (
                branch != "HEAD"
                and read_json("https://api.github.com/repos/" + repo).get(
                    "default_branch"
                )
                != branch
            ):
                raise ValueError("只支持默认分支，请粘贴仓库首页并选择目录。")
        raw = github.download(repo)
    else:
        raw = cn_download("@" + hint + "/" + slug if hint else slug)
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                rooted = "SKILL.md" not in z.namelist()
        except zipfile.BadZipFile as exc:
            raise ValueError("下载内容不是可用的 Skill 压缩包。") from exc
    folders = github.inspect_archive(raw, rooted=rooted)
    if repo and hint:
        folders = [p for p in folders if p == hint]
    elif provider == "skills":
        folders = [
            p
            for p in folders
            if p.split("/")[-1] == slug or (p == "." and repo.split("/")[-1] == slug)
        ]
    elif provider == "tencent":
        folders = ["."] if "." in folders else folders
    if not folders:
        raise ValueError(
            "未找到同名 Skill 目录。请直接打开 GitHub 仓库首页核对现有目录。"
        )
    return raw, rooted, folders


def contents(raw, rooted, folder):
    names = []
    parts = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for f in z.infolist():
            if f.is_dir():
                continue
            path = Path(*f.filename.split("/")[int(rooted) :])
            if not path.is_relative_to(folder):
                continue
            local = path.relative_to(folder)
            if any(
                p.casefold() == ".git" or p.casefold().startswith(".env")
                for p in local.parts
            ):
                raise ValueError("所选 Skill 包含环境配置，请改用检查过的本地目录。")
            name = local.as_posix()
            names.append(name)
            if name in versions.FILES:
                if f.file_size > versions.LIMIT:
                    raise ValueError("说明文件太大，无法安全预览。")
                parts[name] = z.read(f)
    desc = versions.describe(parts)
    return sorted(names), parts["SKILL.md"].decode("utf-8", errors="replace"), desc


def publication(raw, rooted, folder, slug, expected):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        prefix = z.infolist()[0].filename.split("/")[0] if rooted else ""
        path = (Path(prefix) / folder / "_meta.json").as_posix()
        if path not in z.namelist():
            return None
        if z.getinfo(path).file_size > 65536:
            raise ValueError("来源元数据过大。")
        try:
            meta = json.loads(z.read(path))
        except (ValueError, RecursionError) as exc:
            raise ValueError("无法核对来源元数据。") from exc
        if not isinstance(meta, dict) or meta.get("slug", slug) != slug:
            raise ValueError("包内名称与所选来源不一致，请重新核对。")
        version = summary(meta.get("version"))
        if expected and expected != version:
            raise ValueError("包内发布版本与搜索结果不一致，请重新搜索。")
        return version or None


def inspect(root, data, *, save=False):
    link, provider, repo, slug, hint = source(data.get("url"))
    raw, rooted, folders = fetch_archive(link)
    digest = hashlib.sha256(raw).hexdigest()
    if (save or "digest" in data) and data.get("digest") != digest:
        raise ValueError("上游内容有变化，请用原始链接重新预览并核对。")
    folder = data.get("folder")
    if folder is None and not save and len(folders) > 1:
        return dict(url=link, folders=folders, digest=digest)
    if folder is None and not save:
        folder = folders[0]
    if folder not in folders:
        raise ValueError("请选择此来源中的 Skill 目录。")
    names, markdown, version = contents(raw, rooted, folder)
    key = slug or (folder.split("/")[-1] if folder != "." else repo.split("/")[-1])
    published = (
        publication(raw, rooted, folder, slug, data.get("expected"))
        if provider == "tencent"
        else None
    )
    package = repo + " / " + folder if repo else "skillhub.cn / " + link[len(CN) :]
    if save:
        return {
            "item": github.store_snapshot(
                root,
                raw,
                folder,
                digest,
                library.identifier(data.get("key") or key),
                package,
                rooted=rooted,
                listing=link,
            )
        }
    existing = None
    for name, meta in load_yaml(root / "registry.yaml").get("skills", {}).items():
        if (
            isinstance(meta, dict)
            and meta.get("archive_sha256") == digest
            and meta.get("package") == package
        ):
            existing = name
            break
    return dict(
        url=link,
        folder=folder,
        digest=digest,
        name=key,
        files=names,
        markdown=markdown,
        version=version["value"],
        published=published,
        existing=existing,
        repository=repo,
        provider=provider,
    )


def public_listing(value):
    try:
        return source(value)[0]
    except ValueError:
        return None


def handle(root, route, data):
    if route == "search":
        return search(data.get("provider"), data.get("query"))
    if route in {"preview", "import"}:
        return inspect(root, data, save=route == "import")
    if route == "draft":
        from .camp import draft

        return {"draft": draft(data)}
    if route == "camp":
        from .camp import catalog

        return catalog(data)
    raise ValueError("未知的市场操作。")
