"""Preview a public repository and import a single, digest-pinned snapshot."""


from . import fslinks
import hashlib
import io
from pathlib import Path
import re
import shutil
import stat
import ssl
import sys
import tempfile
import unicodedata
import urllib.request
import zipfile

from .library import register, identifier

MAX_DOWNLOAD = 25 * 1024 * 1024
MAX_EXPANDED = 80 * 1024 * 1024
MAX_FILES = 5000


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def repository(value):
    if isinstance(value, str):
        match = re.fullmatch(
            r"(?:https://github\.com/)?([A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*)/?",
            value.strip(),
        )
        if match and len(value) <= 200:
            return match[1].removesuffix(".git")
    raise ValueError(
        "请输入公开仓库，例如 wukongai/skill-hub。仅支持 GitHub 默认分支。"
    )


def download(repo):
    url = "https://codeload.github.com/" + repository(repo) + "/zip/HEAD"
    context = ssl.create_default_context()
    if (
        sys.platform == "darwin"
        and not context.cert_store_stats()["x509_ca"]
        and Path("/etc/ssl/cert.pem").is_file()
    ):
        context.load_verify_locations(cafile="/etc/ssl/cert.pem")
    try:
        with urllib.request.build_opener(
            NoRedirect(), urllib.request.HTTPSHandler(context=context)
        ).open(url, timeout=25) as response:
            data = response.read(MAX_DOWNLOAD + 1)
    except OSError as exc:
        raise ValueError(
            "下载失败，请检查网络、公开仓库地址，或改用本地目录。"
        ) from exc
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("仓库压缩包超过 25 MB，请改用本地目录。")
    return data


def inspect_archive(data, *, rooted=True):
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("压缩包超过 25 MB。")
    start = int(rooted)
    total = 0
    seen = set()
    folders = []
    prefix = None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if len(z.infolist()) > MAX_FILES:
                raise ValueError("仓库文件过多，请改用本地目录。")
            for f in z.infolist():
                parts = f.filename.rstrip("/").split("/")
                key = unicodedata.normalize("NFC", f.filename.rstrip("/")).casefold()
                total += f.file_size
                mode = stat.S_IFMT(f.external_attr >> 16)
                if (
                    total > MAX_EXPANDED
                    or f.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or f.orig_filename != f.filename
                    or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                    or f.flag_bits & 1
                ):
                    raise ValueError("包含链接、加密文件或解压后超过 80 MB。")
                if (
                    (rooted and parts[0] != (prefix or parts[0]))
                    or key in seen
                    or any(
                        p in ("", ".", "..")
                        or "\\" in p
                        or ":" in p
                        or not p.isprintable()
                        for p in parts
                    )
                ):
                    raise ValueError("压缩包路径不安全或重复。")
                prefix = parts[0]
                seen.add(key)
                if (
                    len(parts) > start
                    and parts[-1] == "SKILL.md"
                    and not f.is_dir()
                    and f.file_size
                ):
                    folders.append("/".join(parts[start:-1]) or ".")
    except zipfile.BadZipFile as exc:
        raise ValueError("无法读取仓库压缩包。") from exc
    if not folders:
        raise ValueError("该仓库没有找到 SKILL.md。")
    return sorted(folders)


def preview(value):
    repo = repository(value)
    data = download(repo)
    return {
        "repo": repo,
        "skills": inspect_archive(data),
        "digest": hashlib.sha256(data).hexdigest(),
    }


def import_skill(root, repo, folder, digest, key=None):
    repo = repository(repo)
    data = download(repo)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("远程内容已变化，请重新查看仓库。")
    if folder not in inspect_archive(data):
        raise ValueError("请选择预览列出的 Skill。")
    key = identifier(
        key or (repo.split("/")[1] if folder == "." else folder.split("/")[-1])
    )
    return store_snapshot(root, data, folder, digest, key, repo + " / " + folder)


def store_snapshot(
    root, data, folder, digest, key, package, *, rooted=True, listing=None
):
    """Persist only the selected folder after integrity and path validation."""
    key = identifier(key)
    if hashlib.sha256(data).hexdigest() != digest or folder not in inspect_archive(
        data, rooted=rooted
    ):
        raise ValueError("快照或所选目录已变化，请重新预览。")
    base = root / "imports"
    if fslinks.is_link(base):
        raise ValueError("导入目录不能是链接。")
    base.mkdir(exist_ok=True, mode=0o700)
    staging = Path(tempfile.mkdtemp(dir=base, prefix="snapshot-"))
    dest = staging / key
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for f in z.infolist():
                if f.is_dir():
                    continue
                rel = Path(*f.filename.split("/")[int(rooted) :])
                if not rel.is_relative_to(folder):
                    continue
                local = rel.relative_to(folder)
                if any(
                    p.casefold() == ".git" or p.casefold().startswith(".env")
                    for p in local.parts
                ):
                    raise ValueError("目录含环境配置，请检查后改为本地导入。")
                target = dest / local
                target.parent.mkdir(exist_ok=True, parents=True)
                with z.open(f) as src, target.open("xb") as out:
                    shutil.copyfileobj(src, out)
        return register(
            root, dest, key, repository=package, digest=digest, listing=listing
        )
    except BaseException:
        shutil.rmtree(staging)
        raise
