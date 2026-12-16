"""Additive catalogue operations. Source content always stays with the author."""


from . import fslinks
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4
import re
import yaml

from .config import load_registry


def identifier(value):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[\w][\w.-]{0,79}", value)
        or value.endswith(".")
    ):
        raise ValueError("名称请用中英文、数字、下划线或短横线，长度不超过 80。")
    return value


def directory(value):
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ValueError("请填写目录的完整路径。")
    path = Path(value).expanduser()
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("请使用已存在目录的绝对路径。")
    return path.resolve()


def config_file(root, name, payload, *, previous=None):
    """Check for external edits, keep a byte-for-byte backup, then atomically publish."""
    path = root / name
    if fslinks.is_link(path) or path.parent.resolve() != path.parent:
        raise ValueError("配置路径含链接，请先核对。")
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(
            yaml.safe_dump(payload, allow_unicode=True, sort_keys=False).encode()
        )
    try:
        if previous is None:
            if path.exists():
                raise ValueError("名称已存在，请换一个名称。")
            path.hardlink_to(tmp)
        else:
            backups = root / "backups"
            if fslinks.is_link(backups):
                raise ValueError("请检查备份目录。")
            backups.mkdir(mode=0o700, exist_ok=True)
            with (backups / (uuid4().hex + "-" + path.name)).open("xb") as backup:
                backup.write(previous)
            if fslinks.is_link(path) or path.read_bytes() != previous:
                raise ValueError("配置已变化，请刷新重试。")
            tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def register(root, source, key=None, *, repository=None, digest=None, listing=None):
    source = directory(source)
    marker = source / "SKILL.md"
    if fslinks.is_link(marker) or not marker.is_file() or not marker.stat().st_size:
        raise ValueError("请选中直接包含非空 SKILL.md 的目录。")
    if (
        source == Path.home().resolve()
        or source == root
        or root.is_relative_to(source)
        or "plugins/cache" in source.as_posix()
    ):
        raise ValueError("不要登记主目录、配置目录或插件缓存。")
    key = identifier(key or source.name)
    registry = root / "registry.yaml"
    if fslinks.is_link(registry):
        raise ValueError("不能改写链接配置。")
    previous = registry.read_bytes()
    data = yaml.safe_load(previous)
    if not isinstance(data, dict) or not isinstance(data.get("skills"), dict):
        raise ValueError("请先检查注册表格式。")
    for item in load_registry(root).values():
        if item.source.resolve() == source:
            raise ValueError("该目录已在技能库中，名称为 " + item.key)
        if key.casefold() in (item.key.casefold(), item.display_name.casefold()):
            raise ValueError("名称已存在，请换一个 Skill 名称。")
    info = {"display_name": key, "source": str(source)}
    if repository:
        info.update(owner="third-party", package=repository, archive_sha256=digest)
    if listing:
        info["listing"] = listing
    data["skills"][key] = info
    config_file(root, "registry.yaml", data, previous=previous)
    return {"key": key, **info}


MANAGED = "skill-hub-studio-v1"


def bundle_meta(root, profiles, projects):
    """Classify existing local files without rewriting them or guessing their author."""
    for profile in profiles:
        name = profile["name"]
        linked = sum(name in project["profiles"] for project in projects)
        profile.update(managed=False, linked=linked, revision=None)
        try:
            identifier(name)
        except ValueError:
            continue
        path = root / "profiles" / f"{name}.yaml"
        if (
            fslinks.is_link(path)
            or path.parent.resolve() != path.parent
            or not path.is_file()
        ):
            continue
        raw = path.read_bytes()
        data = yaml.safe_load(raw)
        if data.get("managed_by") == MANAGED and data.get("name") == name:
            profile.update(managed=True, revision=sha256(raw).hexdigest())


def member_sources(root, keys, practice, expected=None):
    from .locations import identity

    registry = load_registry(root)
    if expected is not None and (
        not isinstance(expected, dict) or set(expected) != set(keys)
    ):
        raise ValueError("请刷新后重新核对 Skill 目录。")
    paths = set()
    for key in keys:
        if not isinstance(key, str) or key not in registry:
            raise ValueError("请刷新技能库后重新选择。")
        source = registry[key].source.resolve()
        marker = source / "SKILL.md"
        if (
            not marker.is_file()
            or fslinks.is_link(marker)
            or not marker.stat().st_size
            or "plugins/cache/" in source.as_posix()
            or practice
            and not source.is_relative_to(root.parent / "示例来源")
            or expected is not None
            and identity(source) != expected[key]
        ):
            raise ValueError("该 Skill 的来源不可用或已变化，请刷新后重新选择。")
        if source in paths:
            raise ValueError("同一原文件目录在一个套装中只能加入一次。")
        paths.add(source)
    return paths


def add_members(root, data, practice):
    """Only extend an unchanged, unassigned Studio bundle. Never apply it here."""
    from .agents import PRACTICE, install_dir
    from .install_planner import _ledger

    if set(data) != {"name", "revision", "items"}:
        raise ValueError("请核对套装和成员。")
    name = identifier(data["name"])
    path = root / "profiles" / f"{name}.yaml"
    if fslinks.is_link(path) or path.parent.resolve() != path.parent or not path.is_file():
        raise ValueError("请核对本机套装文件。")
    previous = path.read_bytes()
    profile = yaml.safe_load(previous)
    if (
        not isinstance(profile, dict)
        or profile.get("name") != name
        or profile.get("managed_by") != MANAGED
    ):
        raise ValueError("已有本地配置请先复制为新套装。")
    if sha256(previous).hexdigest() != data["revision"]:
        raise ValueError("套装已变化，请刷新后重新选择。")
    for project in _ledger(root)["projects"].values():
        if not isinstance(project, dict) or not isinstance(
            project.get("profiles"), list
        ):
            raise ValueError("请核对项目关联记录。")
        if name in project["profiles"]:
            raise ValueError("套装已关联项目，请复制后调整。")
    agents = profile.get("adapters")
    keys = profile.get("enable")
    if not isinstance(keys, list) or not isinstance(agents, list) or not agents:
        raise ValueError("请核对套装内容。")
    for agent in agents:
        if practice and agent not in PRACTICE:
            raise ValueError("练习仅允许教学 Agent。")
        install_dir(root, agent, "project")
    items = data["items"]
    if (
        not isinstance(items, list)
        or not items
        or any(
            not isinstance(x, dict)
            or set(x) != {"key", "id"}
            or not isinstance(x["key"], str)
            for x in items
        )
    ):
        raise ValueError("请选择要加入的 Skill。")
    additions = [x["key"] for x in items]
    expected = {x["key"]: x["id"] for x in items}
    old = member_sources(root, keys, practice)
    if old & member_sources(root, additions, practice, expected):
        raise ValueError("已有相同来源的 Skill，请勿重复加入。")
    profile["enable"] = keys + additions
    config_file(root, f"profiles/{name}.yaml", profile, previous=previous)
    return {"name": name, "added": len(additions)}


def create_profile(
    root, name, skills, agents, *, empty=False, practice=False, expected=None
):

    name = identifier(name)
    if empty and skills != []:
        raise ValueError("新建空套装时请勿同时传入成员。")
    for choices in (agents,) if empty else (skills, agents):
        if (
            not isinstance(choices, list)
            or not choices
            or not all(isinstance(x, str) for x in choices)
            or len(choices) != len(set(choices))
        ):
            raise ValueError("请至少选择一项 Skill 和一个 Agent，不要重复选择。")
    member_sources(root, skills, practice, expected)
    from .agents import install_dir

    for agent in agents:
        install_dir(root, agent, "project")
    if any(
        p.stem.casefold() == name.casefold() for p in (root / "profiles").glob("*.yaml")
    ):
        raise ValueError("套装已存在，请改用新名称保存。")
    config_file(
        root,
        f"profiles/{name}.yaml",
        {"name": name, "enable": skills, "adapters": agents, "managed_by": MANAGED},
    )
    return name


def project_path(root, value, practice=False):
    target = directory(value)
    from .agents import RESERVED

    if (
        target.name in RESERVED
        or target.name == "skills"
        and target.parent.name in RESERVED
        or target.as_posix().endswith(("/.gemini/config/skills", "/.gemini/config"))
    ):
        raise ValueError("请选择项目根目录，不能选择 Agent 的技能目录。")
    if (
        target in (Path.home().resolve(), Path(target.anchor))
        or target.is_relative_to(root)
        or root.is_relative_to(target)
        or (practice and target != root.parent / "练习项目")
    ):
        raise ValueError("请选择独立项目目录，不能是主目录或配置目录。")
    return target


def associate(root, project):
    from .install_planner import _ledger

    target = root / "state.yaml"
    previous = target.read_bytes() if target.exists() else None
    state = _ledger(root)
    key = str(project)
    if key not in state["projects"]:
        state["projects"][key] = {"profiles": []}
        config_file(root, "state.yaml", state, previous=previous)
    return key
