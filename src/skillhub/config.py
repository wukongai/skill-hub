"""配置解析层:负责读取 registry.yaml / profiles/*.yaml / adapters/*.yaml 并校验数据契约。

本层只做"读取 + 校验",不做任何文件系统写操作(中心台账除外,v0.2 新增)。
"""

from __future__ import annotations

from . import fslinks

from dataclasses import dataclass
from tempfile import NamedTemporaryFile
from pathlib import Path
from typing import Any

import yaml

# type 字段的合法值。v0.1 只支持 skill;plugin / requirement 是 v0.3 规划(spec 决策 D2、D7)。
VALID_TYPES = {"skill"}

# owner 字段的合法枚举:self = 自研,third-party = 第三方(spec 第 3.1 节)。
VALID_OWNERS = {"self", "third-party"}


@dataclass(frozen=True)
class Skill:
    """registry.yaml 中一条 skill 登记。

    注意:skill 不声明自己支持哪些 agent(spec 决策 D1)——
    SKILL.md 是跨 agent 通用格式,分发到哪些 agent 由 profile 决定。
    """

    key: str  # 全局唯一引用名(CLI 里用它指代 skill)
    display_name: str  # 入口 symlink 的文件名,即 agent 看到的 skill 名(允许中文)
    source: Path  # skill 真实目录的绝对路径,必须含 SKILL.md
    type: str = "skill"  # 预留扩展位:skill | plugin | requirement(v0.1 只认 skill)
    owner: str = "self"  # self | third-party,信息字段不影响行为
    package: str | None = None  # 来源 repo 名,信息字段不影响行为
    category: str | None = None  # 分类,信息字段不影响行为


@dataclass(frozen=True)
class Profile:
    """profiles/*.yaml 中一个可复用启用集合(本项目的第一公民概念)。"""

    name: str
    enable: list[str]  # registry 里的 skill key 列表
    adapters: list[str]  # 该 profile 分发到哪些 agent 入口
    description: str | None = None


@dataclass(frozen=True)
class Adapter:
    """adapters/*.yaml 中一个 agent 的入口规则。新 agent = 新增一个 yaml 文件,零代码改动。"""

    name: str
    entrypoint: Path  # 相对 project 根的入口目录,如 .claude/skills


def load_yaml(path: Path) -> dict[str, Any]:
    """读取一个 yaml 文件;文件不存在或语法错误时报清晰错误而非裸 traceback。"""
    if not path.exists():
        raise SystemExit(f"配置文件不存在: {path}")
    try:
        with path.open("r", encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except yaml.YAMLError as exc:
        raise SystemExit(f"yaml 解析失败: {path}\n{exc}") from exc


def load_registry(root: Path) -> dict[str, Skill]:
    """读取 registry.yaml 并校验每条 skill 的契约(type / owner 枚举)。"""
    path = root / "registry.yaml"
    data = load_yaml(path)
    skills: dict[str, Skill] = {}
    for key, raw in (data.get("skills") or {}).items():
        skill_type = raw.get("type", "skill")
        if skill_type not in VALID_TYPES:
            raise SystemExit(
                f"registry 校验失败({path}): skill '{key}' 的 type 为 '{skill_type}',"
                f"v0.1 仅支持 {sorted(VALID_TYPES)}(plugin/requirement 是 v0.3 规划)"
            )
        owner = raw.get("owner", "self")
        if owner not in VALID_OWNERS:
            raise SystemExit(
                f"registry 校验失败({path}): skill '{key}' 的 owner 为 '{owner}',"
                f"合法值为 {sorted(VALID_OWNERS)}"
            )
        if "source" not in raw:
            raise SystemExit(f"registry 校验失败({path}): skill '{key}' 缺少 source 字段")
        skills[key] = Skill(
            key=key,
            display_name=raw.get("display_name", key),
            source=Path(raw["source"]).expanduser(),
            type=skill_type,
            owner=owner,
            package=raw.get("package"),
            category=raw.get("category"),
        )
    return skills


def list_profiles(root: Path) -> list[Profile]:
    """列出 profiles/ 目录下全部 profile(供 list --profiles 和报错提示用)。"""
    profile_dir = root / "profiles"
    if not profile_dir.exists():
        return []
    return [load_profile(root, p.stem) for p in sorted(profile_dir.glob("*.yaml"))]


def load_profile(root: Path, name: str) -> Profile:
    """读取一个 profile;不存在时报错并列出可用 profile 名,方便用户改命令。"""
    path = root / "profiles" / f"{name}.yaml"
    if not path.exists():
        available = sorted(p.stem for p in (root / "profiles").glob("*.yaml"))
        raise SystemExit(
            f"profile 不存在: {name}\n可用 profile: {', '.join(available) or '(无)'}"
        )
    data = load_yaml(path)
    return Profile(
        name=data.get("name", name),
        enable=list(data.get("enable") or []),
        adapters=list(data.get("adapters") or []),
        description=data.get("description"),
    )


def load_adapter(root: Path, name: str) -> Adapter:
    """读取一个 adapter;不存在时报错并列出可用 adapter 名。"""
    from .agents import PROJECT, PRACTICE
    path = root / "adapters" / f"{name}.yaml"
    if not path.exists() and name in PROJECT and name not in PRACTICE:
        return Adapter(name=name,entrypoint=Path(PROJECT[name]))
    if not path.exists():
        available = sorted(p.stem for p in (root / "adapters").glob("*.yaml"))
        raise SystemExit(
            f"adapter 不存在: {name}\n可用 adapter: {', '.join(available) or '(无)'}"
        )
    data = load_yaml(path)
    if "entrypoint" not in data:
        raise SystemExit(f"adapter 校验失败({path}): 缺少 entrypoint 字段")
    return Adapter(name=data.get("name", name), entrypoint=Path(data["entrypoint"]))


# ---------------------------------------------------------------------------
# 中心台账(v0.2):记录本机哪些项目装了哪些 profile
# state.yaml 在 .gitignore 中(本机状态,不进版本控制,见 spec 决策 D9)
# ---------------------------------------------------------------------------


def state_path(root: Path) -> Path:
    return root / "state.yaml"


def load_state(root: Path) -> dict[str, Any]:
    """读台账;缺失或损坏时当空台账处理(鲁棒,spec 决策 D13)。"""
    path = state_path(root)
    if not path.exists():
        return {"projects": {}}
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    except yaml.YAMLError:
        return {"projects": {}}
    data.setdefault("projects", {})
    return data


def save_state(root: Path, state: dict[str, Any]) -> None:
    target = state_path(root)
    if fslinks.is_link(target):
        raise SystemExit("台账是符号链接，请先核对存储位置。")
    with NamedTemporaryFile("w", dir=root, prefix=".state-", encoding="utf-8", delete=False) as fh:
        temp = Path(fh.name)
        try:
            yaml.safe_dump(state, fh, allow_unicode=True, sort_keys=True)
            fh.close()
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)


def record_apply(root: Path, project: Path, profile_name: str, now: str) -> None:
    """apply 成功后登记台账:profile 去重追加 + 更新 last_apply。"""
    state = load_state(root)
    key = str(project.resolve())
    entry = state["projects"].setdefault(key, {"profiles": [], "last_apply": None})
    if profile_name not in entry["profiles"]:
        entry["profiles"].append(profile_name)
        entry["profiles"].sort()
    entry["last_apply"] = now
    save_state(root, state)


def forget_project(root: Path, project: Path) -> bool:
    """从台账移除一个项目;返回它此前是否在台账里。只改台账,不碰文件系统。"""
    state = load_state(root)
    key = str(project.resolve())
    if key in state["projects"]:
        del state["projects"][key]
        save_state(root, state)
        return True
    return False
