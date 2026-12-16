"""Local, explicitly scoped observations. Never execute or import a discovered skill."""

from __future__ import annotations

from . import fslinks

import json
import stat
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .config import load_adapter, load_profile, load_registry, load_yaml
from .state import new_id, now_iso


def options(root: Path, project: Path | None, home: Path):
    roots = {"global": str(home)}
    if project and project != home:
        roots["project"] = str(project)
    return {
        "roots": roots,
        "adapters": sorted(p.stem for p in (root / "adapters").glob("*.yaml")),
    }


def _problem(exc):
    if isinstance(exc, PermissionError):
        return "权限不足"
    if isinstance(exc, FileNotFoundError):
        return "目录或目标不存在"
    if isinstance(exc, NotADirectoryError):
        return "入口不是目录"
    return "读取失败，请检查配置、权限或循环链接"


def _plugins(home, cancelled, failures):
    cache = home / ".claude/plugins/cache"
    enabled = {}
    try:
        settings = json.loads(
            (home / ".claude/settings.json").read_text(encoding="utf-8")
        )
        enabled = settings.get("enabledPlugins") or {}
        if not isinstance(enabled, dict):
            raise ValueError()
    except (OSError, ValueError, AttributeError):
        failures.append("插件启用配置不可读，启用状态未知")
        enabled = {}

    def folders(path):
        try:
            return sorted(
                x for x in path.iterdir() if not fslinks.is_link(x) and x.is_dir()
            )
        except OSError as exc:
            failures.append(f"{path} · {_problem(exc)}")
            return []

    for vendor in folders(cache):
        for plugin in folders(vendor):
            key = f"{plugin.name}@{vendor.name}"
            flag = enabled.get(key)
            for version in folders(plugin):
                if cancelled():
                    raise InterruptedError
                skills = version / "skills"
                if fslinks.is_link(skills) or not skills.is_dir():
                    failures.append(f"{key} · 未找到可读取的组件清单")
                    continue
                for component in folders(skills):
                    if (component / "SKILL.md").is_file():
                        yield dict(
                            plugin=key,
                            version=version.name,
                            name=component.name,
                            path=str(component),
                            enabled="配置启用"
                            if flag is True
                            else "配置禁用"
                            if flag is False
                            else "未知",
                        )


def read_observations(root, failures):
    """Optional host receipts are specific to one agent, path and resolved source."""
    path = root / ".skillhub/observations.json"
    evidence = {}
    now = datetime.now(timezone.utc)
    try:
        if not path.exists():
            return evidence
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ValueError
        for row in rows:
            key = (row["agent"], row["path"], row["source"])
            if not all(isinstance(v, str) for v in key):
                raise ValueError
            start = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
            if start > now or end <= start:
                raise ValueError
            label = {"recognized": "宿主已识别", "executed": "有运行记录"}[row["level"]]
            if key not in evidence or start > evidence[key][0]:
                evidence[key] = (
                    start,
                    dict(
                        label="记录已过期" if end <= now else label,
                        time=start.isoformat(),
                    ),
                )
    except (OSError, KeyError, ValueError, TypeError, AttributeError, RecursionError):
        failures.append("宿主观察记录格式不完整或不可读，未采用")
        return {}
    return {key: value[1] for key, value in evidence.items()}


def _snapshot(mode):
    return dict(
        schema=1,
        id=new_id("scan"),
        mode=mode,
        time=now_iso(),
        status="complete",
        assets=[],
        entries=[],
        issues=[],
        plugins=[],
        ranges=[],
        limitations=[
            "独立资产按可解析的 SKILL.md 所在目录去重。登记记录与入口分别计数。",
            "仅使用文件、配置与可选的已有宿主记录，不主动执行 Skill。",
        ],
    )


def inspect_skills(
    root: Path,
    project: Path | None = None,
    *,
    home: Path | None = None,
    scopes=None,
    adapters=None,
    plugins=False,
    workbench=False,
    cancelled: Callable[[], bool] = lambda: False,
):
    home = (home or Path.home()).resolve()
    project = project.resolve() if project else None
    opts = options(root, project, home)
    scopes = list(opts["roots"]) if scopes is None else scopes
    adapters = opts["adapters"] if adapters is None else adapters
    for values, allowed in [(scopes, opts["roots"]), (adapters, opts["adapters"])]:
        if (
            not isinstance(values, list)
            or not values
            or not all(isinstance(v, str) and v in allowed for v in values)
            or len(set(values)) != len(values)
        ):
            raise ValueError("请选择有效且不重复的扫描范围和 Agent")
    if not isinstance(plugins, bool) or plugins and "global" not in scopes:
        raise ValueError("插件观察需要选择全局范围")
    r = _snapshot("local")
    cache = (home / ".claude/plugins/cache").resolve()
    assets = {}
    sources = {}
    profiles = {}
    failures = []

    def issue(kind, name, path, detail, source=None):
        r["issues"].append(
            dict(kind=kind, name=name, path=str(path), detail=detail, source=source)
        )

    def asset(source, name):
        return assets.setdefault(
            source, dict(name=name, source=source, keys=[], verified="未验证")
        )

    def checkpoint():
        if cancelled():
            raise InterruptedError

    checkpoint()
    try:
        registry = load_registry(root)
    except (SystemExit, OSError, ValueError, TypeError, AttributeError):
        registry = {}
        failures.append("注册表不可读，登记状态未知")
    for key, skill in registry.items():
        checkpoint()
        try:
            if not isinstance(skill.display_name, str) or not isinstance(key, str):
                failures.append("注册表项目的名称格式无效")
                continue
            source = skill.source.expanduser().resolve(strict=True)
            if source.is_relative_to(cache):
                issue(
                    "插件缓存",
                    skill.display_name,
                    source,
                    "不能作为维护源，请检查登记路径",
                )
                continue
            if not stat.S_ISREG((source / "SKILL.md").stat().st_mode):
                raise ValueError
            sources[key] = str(source)
            asset(str(source), skill.display_name)["keys"].append(key)
        except (OSError, RuntimeError, ValueError) as exc:
            issue(
                "来源异常",
                skill.display_name,
                skill.source,
                _problem(exc) + "，请检查登记目录与 SKILL.md",
            )
    try:
        state = root / "state.yaml"
        projects = load_yaml(state).get("projects") or {} if state.exists() else {}
        if not isinstance(projects, dict):
            raise ValueError
    except (SystemExit, OSError, ValueError, AttributeError):
        projects = {}
        failures.append("台账不可读，无法核对分配意图")
    receipts = read_observations(root, failures)
    names = defaultdict(set)
    for scope in scopes:
        base = Path(opts["roots"][scope])
        tracked = projects.get(str(base)) or {}
        assigned = tracked.get("profiles", []) if isinstance(tracked, dict) else None
        if not isinstance(assigned, list):
            failures.append("项目台账格式错误")
            assigned = []
        for pname in assigned:
            if not isinstance(pname, str) or pname not in {
                p.stem for p in (root / "profiles").glob("*.yaml")
            }:
                failures.append(f"{scope} · 找不到已分配的 Profile")
                continue
            try:
                profile = load_profile(root, pname)
                if not all(
                    isinstance(value, str)
                    for value in profile.adapters + profile.enable
                ):
                    raise ValueError
                profiles[pname] = profile
            except (SystemExit, OSError, ValueError, TypeError, AttributeError):
                failures.append(f"{pname} · 分配清单不可读")
        requested=[(name,None) for name in adapters]
        if workbench and scope=="project":
            from .agents import scan_dirs
            requested=[(name,Path(rel)) for name,rel in scan_dirs(root,scope,False)
               if name in adapters or (base/rel).exists()]
        for agent, directory in requested:
            checkpoint()
            row = dict(scope=scope, agent=agent, path=str(base), error="", count=None)
            r["ranges"].append(row)
            try:
                rel = directory or load_adapter(root, agent).entrypoint
                if rel.is_absolute() or ".." in rel.parts or not rel.parts:
                    raise ValueError
                folder = base / rel
                row["path"] = str(folder)
                if not folder.resolve().is_relative_to(base) or (workbench and folder.resolve()!=folder):
                    raise ValueError
                items = sorted(folder.iterdir())
            except (
                OSError,
                RuntimeError,
                SystemExit,
                ValueError,
                TypeError,
                AttributeError,
            ) as exc:
                row["error"] = _problem(exc)
                continue
            row["count"] = len(items)
            expected = defaultdict(list)
            for pname in assigned:
                if (
                    not isinstance(pname, str)
                    or pname not in profiles
                    or agent not in profiles[pname].adapters
                ):
                    continue
                for key in profiles[pname].enable:
                    if key in sources:
                        expected[(registry[key].display_name, sources[key])].append(
                            pname
                        )
                    elif key not in registry:
                        issue("登记缺失", str(key), folder, f"请核对 {pname} 的引用")
            for path in items:
                checkpoint()
                source = None
                kind = "身份待确认"
                try:
                    target = path.resolve(strict=True)
                    if target.is_relative_to(cache):
                        kind = "插件缓存"
                    elif stat.S_ISREG((target / "SKILL.md").stat().st_mode):
                        source = str(target)
                        obj = asset(source, path.name)
                        kind = "已登记" if obj["keys"] else "手工入口"
                        names[path.name.casefold()].add(source)
                except FileNotFoundError:
                    if fslinks.is_link(path) and not path.exists():
                        kind = "断链"
                except (OSError, RuntimeError):
                    pass
                intended = expected.pop((path.name, source), [])
                if kind in ("断链", "身份待确认"):
                    issue(
                        kind,
                        path.name,
                        path,
                        "目标已不存在，请核对原始链接"
                        if kind == "断链"
                        else "无法确认有效的 SKILL.md，请检查文件类型、链接和权限",
                    )
                r["entries"].append(
                    dict(
                        name=path.name,
                        path=str(path),
                        scope=scope,
                        agent=agent,
                        source=source,
                        kind=kind,
                        profiles=intended,
                        evidence=receipts.get((agent, str(path), source)),
                    )
                )
            for (name, source), wanted in expected.items():
                issue(
                    "分配偏差",
                    name,
                    folder / name,
                    f"{', '.join(wanted)} 期望指向 {source}，请核对缺失或指向变化",
                    source,
                )
    for e in r["entries"]:
        if e["source"] and len(names[e["name"].casefold()]) > 1:
            issue(
                "同名异源",
                e["name"],
                e["path"],
                "名称相同但来源不同，请比较来源与作用域",
                e["source"],
            )
    if plugins:
        r["plugins"] = list(_plugins(home, cancelled, failures))
        r["limitations"].append(
            "仅检查 Claude Code 全局插件缓存及配置，缓存版本不证明正在运行。"
        )
        for plugin in r["plugins"]:
            if plugin["name"].casefold() in names:
                issue(
                    "跨通道同名",
                    plugin["name"],
                    plugin["path"],
                    "插件与文件入口同名，请分开核对，未合并身份",
                )
    else:
        r["limitations"].append("本次未选择插件观察。")
    r["assets"] = list(assets.values())
    r["limitations"].extend(dict.fromkeys(failures))
    good = sum(not s["error"] for s in r["ranges"])
    if not good:
        r["status"] = "failed"
    elif failures or good < len(r["ranges"]):
        r["status"] = "partial"
    checkpoint()
    return r


def demo_report():
    r = _snapshot("demo")
    r["time"] = "2026-10-17T08:00:00+00:00"
    for scope, agent in [("global", "codex"), ("project", "claude-code")]:
        r["ranges"].append(
            dict(scope=scope, agent=agent, path=f"/demo/{scope}", error="", count=0)
        )
    for n, (name, registered) in enumerate(
        [
            ("文稿校对", True),
            ("Writing Helper", False),
            ("数据分析", True),
            ("文稿校对", False),
            ("排版助手", True),
            ("周报整理", True),
        ]
    ):
        source = f"/demo/library/{n}/{name}"
        r["assets"].append(
            dict(
                name=name,
                source=source,
                keys=[f"demo-{n}"] if registered else [],
                verified="未验证",
            )
        )
        for k in [0, 1] if n in (1, 2) else [n % 2]:
            row = r["ranges"][k]
            row["count"] += 1
            path = row["path"] + "/" + name
            r["entries"].append(
                dict(
                    name=name,
                    path=path,
                    scope=row["scope"],
                    agent=row["agent"],
                    source=source,
                    kind="已登记" if registered else "手工入口",
                    profiles=["writing"] if registered else [],
                )
            )
            if name == "文稿校对":
                r["issues"].append(
                    dict(
                        kind="同名异源",
                        name=name,
                        path=path,
                        detail="两个入口名称相同，来源不同。请核对项目和全局版本。",
                        source=source,
                    )
                )
    r["ranges"][1]["count"] += 1
    broken = "/demo/project/Research Notes"
    r["entries"].append(
        dict(
            name="Research Notes",
            path=broken,
            scope="project",
            agent="claude-code",
            source=None,
            kind="断链",
            profiles=[],
        )
    )
    r["issues"].append(
        dict(
            kind="断链",
            name="Research Notes",
            path=broken,
            detail="入口还在，但目标目录已不存在。先查来源与移动记录，不能据此删除其他同名入口。",
            source=None,
        )
    )
    r["plugins"] = [
        dict(
            plugin="studio@demo",
            version="1.0",
            name="资料索引",
            path="/demo/plugins/index",
            enabled="未知",
        ),
        dict(
            plugin="studio@demo",
            version="1.0",
            name="图表助手",
            path="/demo/plugins/chart",
            enabled="配置启用",
        ),
    ]
    r["limitations"].append("固定教学样例，未读取本机。")
    return r
