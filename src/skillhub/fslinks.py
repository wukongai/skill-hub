"""Directory links for Skill installs. Only remove an unchanged link, never its target."""

import os
from pathlib import Path
import stat


def junction_info(info):
    return getattr(info, "st_reparse_tag", 0) == getattr(
        stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003
    )


def junction(path):
    if os.name != "nt":
        return False
    try:
        return junction_info(path.lstat())
    except (OSError, ValueError):
        return False


def is_link(path):
    return path.is_symlink() or junction(path)


def clean_target(value):
    # os.readlink returns the NT substitution path for a directory junction.
    if value.startswith("\\\\?\\UNC\\"):
        return "\\\\" + value[8:]
    return value.removeprefix("\\\\?\\")


def target(path):
    raw = os.readlink(path)
    return Path(clean_target(raw) if os.name == "nt" else raw)


def create(path, source):
    source = Path(source)
    if os.name != "nt":
        path.symlink_to(source, target_is_directory=True)
        return "symlink"
    if not source.is_absolute() or not source.is_dir() or not path.is_absolute():
        raise ValueError("请选择已有的本地原件和可写的安装目录。")
    if source.drive.startswith("\\\\") or path.drive.startswith("\\\\"):
        raise ValueError("目录联接需要本地磁盘。请将原件和项目放到本地 NTFS 目录。")
    if path.parent.resolve(strict=True) != path.parent or os.path.lexists(path):
        raise ValueError("安装目录已变化或已有同名内容，请重新预览。")
    try:
        # CPython's native helper creates a directory mount point without a shell.
        import _winapi

        _winapi.CreateJunction(str(source), str(path))
    except (AttributeError, OSError) as error:
        raise ValueError(
            "无法创建目录联接。请检查同名目录和写入权限，改用当前用户可写的本地 NTFS 目录后重新预览。"
            "原件仍保留在技能库，可以继续查看与学习。"
        ) from error
    return "junction"


def matches(path, source, kind=None):
    try:
        return (
            path.parent.resolve(strict=True) == path.parent
            and is_link(path)
            and (kind is None or kind == ("junction" if junction(path) else "symlink"))
            and target(path) == Path(source)
        )
    except (OSError, RuntimeError, ValueError):
        return False


def remove(path, source, kind=None):
    if not matches(path, source, kind):
        raise ValueError("安装位置已变化，已停止撤销。")
    if junction(path):
        os.rmdir(path)
    else:
        path.unlink()
