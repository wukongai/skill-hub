"""skillhub CLI:list / apply / doctor / diff / status / forget 命令的实现。

退出码契约(可进 CI / cron):
  apply  — 全部成功 0;任何报错 1
  doctor — 无 broken 为 0;有 broken 为 1(foreign 仅警告)
  diff   — 与 profile 完全一致为 0;有 missing 或 extra 为 1
  status — 任一项目有 broken 或 missing 为 1;否则 0
"""

from __future__ import annotations

from . import fslinks

import argparse
import json
import os
import sys
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .config import (
    Adapter,
    Profile,
    Skill,
    forget_project,
    list_profiles,
    load_adapter,
    load_profile,
    load_registry,
    load_state,
    record_apply,
)


def repo_root() -> Path:
    """缺省的 hub 仓库根:从本文件位置向上推导(src/skillhub/cli.py → 仓库根)。"""
    return Path(__file__).resolve().parents[2]


def now_stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 输出对齐工具:中文等东亚宽字符在终端占 2 列,直接 str.ljust 会错位
# ---------------------------------------------------------------------------


def display_width(text: str) -> int:
    """计算字符串在终端的显示宽度(东亚宽字符 W/F 算 2 列,其余算 1 列)。"""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def pad(text: str, width: int) -> str:
    """按显示宽度补空格到指定列宽(替代 str.ljust)。"""
    return text + " " * max(0, width - display_width(text))


def print_table(rows: list[list[str]]) -> None:
    """打印一张按显示宽度对齐的表格(首行视为表头)。"""
    if not rows:
        return
    widths = [max(display_width(row[i]) for row in rows) for i in range(len(rows[0]))]
    for row in rows:
        cells = [pad(cell, widths[i]) for i, cell in enumerate(row[:-1])] + [row[-1]]
        print("  ".join(cells))


# ---------------------------------------------------------------------------
# 共享扫描层:doctor / diff / status 都基于这两个纯计算函数,避免逻辑重复
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LinkIssue:
    level: str  # broken | foreign
    path: Path
    target: Path


def scan_links(root: Path, project: Path) -> list[LinkIssue]:
    """扫描项目所有 adapter 入口下的 symlink,返回 broken/foreign 问题列表(不打印)。"""
    registry = load_registry(root)
    known_sources = {skill.source.resolve() for skill in registry.values()}
    issues: list[LinkIssue] = []
    from .agents import scan_dirs
    dirs = {load_adapter(root, path.stem).entrypoint for path in (root / "adapters").glob("*.yaml")}
    dirs.update(Path(path) for _, path in scan_dirs(root, "project", False))
    for entrypoint in sorted(project / rel for rel in dirs):
        if not entrypoint.is_dir():
            continue
        for item in sorted(entrypoint.iterdir()):
            if not fslinks.is_link(item):
                continue
            target = fslinks.target(item)
            if not item.exists():
                issues.append(LinkIssue("broken", item, target))
            elif item.resolve() not in known_sources:
                issues.append(LinkIssue("foreign", item, target))
    return issues


def scan_drift(
    root: Path, profile: Profile, project: Path
) -> tuple[list[Path], list[str]]:
    """对账:返回 (missing 路径列表, extra 描述列表)。不打印。

    missing:profile 期望但项目没有(或指向错)的链接。
    extra:入口目录里指向 registry 内 source、但不在 enable 列表的链接(指向 registry 外的归 foreign,不算 extra)。
    """
    registry = load_registry(root)
    source_to_key = {skill.source.resolve(): key for key, skill in registry.items()}
    enabled = set(profile.enable)
    missing: list[Path] = []
    extra: list[str] = []
    for adapter_name in profile.adapters:
        adapter = load_adapter(root, adapter_name)
        entrypoint = project / adapter.entrypoint
        for key in profile.enable:
            skill = registry[key]
            dest = entrypoint / skill.display_name
            if not (fslinks.is_link(dest) and dest.resolve() == skill.source.resolve()):
                missing.append(dest)
        if entrypoint.is_dir():
            for item in sorted(entrypoint.iterdir()):
                if not fslinks.is_link(item):
                    continue
                key = source_to_key.get(item.resolve())
                if key is not None and key not in enabled:
                    extra.append(f"{item} (registry key: {key})")
    return missing, extra


# ---------------------------------------------------------------------------
# apply:按 profile 在目标项目创建入口 symlink(两遍式:先全量预检,再执行)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LinkTask:
    adapter: Adapter
    skill: Skill
    dest: Path


def collect_tasks(root: Path, profile: Profile, project: Path) -> list[LinkTask]:
    """第一遍:收集 profile 全部 (adapter × skill) 任务,并校验 enable 引用合法。"""
    registry = load_registry(root)
    unknown = [key for key in profile.enable if key not in registry]
    if unknown:
        raise SystemExit(
            f"profile '{profile.name}' 引用了 registry 中不存在的 skill: {', '.join(unknown)}\n"
            f"可用 key: {', '.join(sorted(registry))}\n"
            f"建议: 修正 profiles/{profile.name}.yaml 的 enable 列表,或先在 registry.yaml 登记"
        )
    tasks: list[LinkTask] = []
    for adapter_name in profile.adapters:
        adapter = load_adapter(root, adapter_name)
        for key in profile.enable:
            skill = registry[key]
            dest = project / adapter.entrypoint / skill.display_name
            tasks.append(LinkTask(adapter=adapter, skill=skill, dest=dest))
    return tasks


def precheck_tasks(tasks: list[LinkTask]) -> None:
    """全量预检:动手前发现所有问题,避免做一半失败(spec 决策 D3)。"""
    problems: list[str] = []
    for skill in {task.skill for task in tasks}:
        if not skill.source.is_dir():
            problems.append(f"source 不存在或不是目录: {skill.key} → {skill.source}")
        elif not (skill.source / "SKILL.md").is_file():
            problems.append(
                f"source 缺少 SKILL.md: {skill.key} → {skill.source / 'SKILL.md'}"
            )
    for task in tasks:
        if task.dest.exists() and not fslinks.is_link(task.dest):
            problems.append(
                f"目标已被真实文件/目录占用,拒绝覆盖: {task.dest}\n"
                f"  建议: 人工确认后移走该路径,或从 profile 中移除对应 skill"
            )
    if problems:
        raise SystemExit("apply 预检失败,未执行任何修改:\n" + "\n".join(problems))


def apply_profile(
    root: Path, profile: Profile, project: Path, dry_run: bool = False
) -> int:
    """对 profile 中每个 (adapter × skill) 创建 symlink。幂等:重复执行零动作。"""
    tasks = collect_tasks(root, profile, project)
    if not tasks:
        raise SystemExit("套装没有可分发的成员，请先选择 Skill 和 Agent。")
    precheck_tasks(tasks)
    changed = 0
    for task in tasks:
        source = task.skill.source
        dest = task.dest
        if fslinks.is_link(dest):
            if dest.resolve() == source.resolve():
                continue
            if dry_run:
                print(f"relink {dest} -> {source}")
            else:
                if fslinks.junction(dest):
                    raise SystemExit("已有目录联接指向其他原件，请核对后再操作。")
                dest.unlink()
                fslinks.create(dest, source)
                print(f"relinked {dest} -> {source}")
        else:
            if dry_run:
                print(f"link {dest} -> {source}")
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                fslinks.create(dest, source)
                print(f"linked {dest} -> {source}")
        changed += 1
    if changed == 0:
        print(f"ok: 项目已与 profile '{profile.name}' 一致,无需变更")
    return changed


# ---------------------------------------------------------------------------
# doctor / diff:基于共享扫描层
# ---------------------------------------------------------------------------


def doctor(root: Path, project: Path) -> int:
    """体检 symlink:broken(计入退出码)+ foreign(仅警告)。"""
    issues = scan_links(root, project)
    broken = sum(1 for i in issues if i.level == "broken")
    foreign = sum(1 for i in issues if i.level == "foreign")
    for issue in issues:
        print(f"{issue.level}: {issue.path} -> {issue.target}")
    print(f"{broken} broken, {foreign} foreign")
    return 1 if broken else 0


def diff_profile(root: Path, profile: Profile, project: Path) -> int:
    """只读双向对账:missing + extra。"""
    registry = load_registry(root)
    unknown = [key for key in profile.enable if key not in registry]
    if unknown:
        raise SystemExit(
            f"profile '{profile.name}' 引用了 registry 中不存在的 skill: {', '.join(unknown)}\n"
            f"可用 key: {', '.join(sorted(registry))}"
        )
    missing, extra = scan_drift(root, profile, project)
    for dest in missing:
        print(f"missing: {dest}")
    for desc in extra:
        print(f"extra: {desc}")
    if not missing and not extra:
        print(f"ok: 项目与 profile '{profile.name}' 完全一致")
        return 0
    print(f"{len(missing)} missing, {len(extra)} extra")
    return 1


# ---------------------------------------------------------------------------
# status / forget(v0.2):基于中心台账的全局视图
# ---------------------------------------------------------------------------


def project_summary(root: Path, project: Path, profiles: list[str]):
    """Compare each adapter with the union of its own active profiles."""
    by_adapter: dict[str, set[str]] = {}
    enabled: dict[str, None] = {}
    for name in profiles:
        try:
            profile = load_profile(root, name)
        except SystemExit:
            continue  # Historical assignments can outlive their profile.
        enabled.update(dict.fromkeys(profile.enable))
        for agent in profile.adapters:
            by_adapter.setdefault(agent, set()).update(profile.enable)
    from .state import list_change_records
    direct = [
        r for r in list_change_records(root)
        if r.scope in ("project", "global") and r.project == str(project)
        and not r.rolled_back_at and r.created
    ]
    if direct:
        sources = {str(s.source.resolve()): k for k, s in load_registry(root).items()}
        from .agents import scan_dirs
        dirs = {project / path: name for name, path in scan_dirs(root,"project",False)}
        for record in direct:
            for item in record.created:
                agent = dirs.get(Path(item["path"]).parent)
                key = sources.get(item["source"])
                if agent and key:
                    enabled[key] = None
                    by_adapter.setdefault(agent, set()).add(key)
    missing, extra = set(), set()
    for agent, keys in by_adapter.items():
        needed, surplus = scan_drift(root, Profile("union", sorted(keys), [agent]), project)
        missing.update(needed)
        extra.update(surplus)
    return len(missing), len(extra), list(enabled)


def _project_row(root: Path, project_str: str, entry: dict) -> tuple[list[str], bool]:
    """算出某项目在 status 矩阵里的一行 + 它是否"有问题"(broken 或 missing)。"""
    project = Path(project_str)
    profiles = entry.get("profiles", [])
    issues = scan_links(root, project)
    broken = sum(1 for i in issues if i.level == "broken")
    foreign = sum(1 for i in issues if i.level == "foreign")
    total_missing, total_extra, _ = project_summary(root, project, profiles)
    health = (
        "ok" if broken == 0 and foreign == 0 else f"{broken} broken, {foreign} foreign"
    )
    drift = (
        "ok"
        if total_missing == 0 and total_extra == 0
        else f"{total_missing} missing, {total_extra} extra"
    )
    has_problem = broken > 0 or total_missing > 0
    row = [project.name, ",".join(profiles) or "-", health, drift]
    return row, has_problem


def status(root: Path, board_path: Path | None = None) -> int:
    """读台账,实时核对每个项目的健康 + 漂移,输出矩阵(并可选生成 markdown 看板)。"""
    state = load_state(root)
    projects = state.get("projects", {})
    if not projects:
        print("台账为空:还没有用 apply 装过任何项目(或都已 forget)")
        return 0
    rows = [["项目", "profiles", "健康", "漂移"]]
    any_problem = False
    for project_str in sorted(projects):
        row, has_problem = _project_row(root, project_str, projects[project_str])
        rows.append(row)
        any_problem = any_problem or has_problem
    print_table(rows)
    if board_path is not None:
        _write_board(board_path, rows, projects)
        print(f"\n看板已生成: {board_path}")
    return 1 if any_problem else 0


def _write_board(board_path: Path, rows: list[list[str]], projects: dict) -> None:
    """把 status 矩阵写成带 frontmatter 的 markdown 看板(可进 OB Bases)。"""
    lines = [
        "---",
        "type: skillhub-board",
        f"generated_at: {now_stamp()}",
        f"project_count: {len(projects)}",
        "---",
        "",
        "# skillhub 全局状态看板",
        "",
        "| " + " | ".join(rows[0]) + " |",
        "|" + "|".join(["---"] * len(rows[0])) + "|",
    ]
    for row in rows[1:]:
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    board_path.parent.mkdir(parents=True, exist_ok=True)
    board_path.write_text("\n".join(lines), encoding="utf-8")


def forget(root: Path, project: Path) -> int:
    """从台账移除一个项目(不碰文件系统)。"""
    if forget_project(root, project):
        print(f"已从台账移除: {project}")
    else:
        print(f"台账中没有这个项目: {project}")
    return 0


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------


def list_skills(root: Path) -> None:
    registry = load_registry(root)
    rows = [["KEY", "名称", "来源包", "SOURCE"]]
    for key, skill in sorted(registry.items()):
        rows.append([key, skill.display_name, skill.package or "-", str(skill.source)])
    print_table(rows)


def list_all_profiles(root: Path) -> None:
    profiles = list_profiles(root)
    rows = [["PROFILE", "SKILLS", "ADAPTERS", "描述"]]
    for profile in profiles:
        rows.append(
            [
                profile.name,
                str(len(profile.enable)),
                ",".join(profile.adapters),
                profile.description or "-",
            ]
        )
    print_table(rows)


def _json_or_text(value: object, text_value: str, as_json: bool) -> None:
    print(
        json.dumps(asdict(value), ensure_ascii=False, indent=2)
        if as_json
        else text_value
    )


def _load_answers(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        value = json.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"无法读取结构化回答:{path}\n{exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit("--answers 必须指向一个 JSON object。")
    return value


def _warn_profile_alias(profile: str) -> None:
    if profile == "commercial":
        print(
            "提示:commercial 已弃用,本次按 production 治理档位执行。", file=sys.stderr
        )


def inventory_report(root: Path, project: Path | None = None) -> dict:
    from .inventory import build_inventory

    return build_inventory(root, project)


# ---------------------------------------------------------------------------
# 命令行入口
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillhub",
        description="Skill Hub 本地学习与管理工作台。查找、阅读和体检 Skill，按需安装到 Agent 目录。",
    )
    parser.add_argument("--root", type=Path, default=None, help="配置目录，优先于 SKILLHUB_HOME")
    sub = parser.add_subparsers(dest="cmd", required=True)

    list_p = sub.add_parser("list", help="列出 registry 全部 skill")
    list_p.add_argument("--profiles", action="store_true", help="改为列出全部 profile")

    apply_p = sub.add_parser("apply", help="按 profile 在项目创建入口 symlink")
    apply_p.add_argument(
        "--profile", required=True, help="profile 名(profiles/ 下的文件名)"
    )
    apply_p.add_argument(
        "--project", type=Path, required=True, help="目标项目路径(~ 表示全局)"
    )
    apply_p.add_argument(
        "--dry-run", action="store_true", help="只打印将执行的动作,不落盘"
    )
    apply_p.add_argument("--no-track", action="store_true", help="执行但不写入中心台账")

    doctor_p = sub.add_parser("doctor", help="体检项目入口 symlink(broken/foreign)")
    doctor_p.add_argument("--project", type=Path, required=True, help="目标项目路径")

    doctor_install_p = sub.add_parser(
        "doctor-install", help="审计项目 Skill 安装暴露"
    )
    doctor_install_p.add_argument(
        "--project", type=Path, required=True, help="目标项目路径"
    )
    doctor_install_p.add_argument(
        "--profile", default=None, help="安装 profile 名,如 content-writing"
    )
    doctor_install_p.add_argument("--json", action="store_true", help="输出 JSON 报告")

    doctor_global_p = sub.add_parser(
        "doctor-global", help="审计用户级全局 Skill 暴露"
    )
    doctor_global_p.add_argument(
        "--adapter", default="codex", help="adapter 名,如 codex 或 claude-code"
    )
    doctor_global_p.add_argument("--json", action="store_true", help="输出 JSON 报告")

    diff_p = sub.add_parser(
        "diff", help="只读对账:项目与 profile 的差异(missing/extra)"
    )
    diff_p.add_argument("--profile", required=True, help="profile 名")
    diff_p.add_argument("--project", type=Path, required=True, help="目标项目路径")

    status_p = sub.add_parser("status", help="全局视图:台账内所有项目的健康 + 漂移")
    status_p.add_argument(
        "--board", type=Path, default=None, help="额外生成 markdown 看板到该路径"
    )

    forget_p = sub.add_parser("forget", help="从中心台账移除一个项目(不碰文件系统)")
    forget_p.add_argument(
        "--project", type=Path, required=True, help="要移除的项目路径"
    )

    serve_p = sub.add_parser(
        "serve", help="启动本机工作台，导入、分发、核验与撤销"
    )
    serve_p.add_argument(
        "--host", default="127.0.0.1", help="监听地址(默认仅本机 127.0.0.1)"
    )
    serve_p.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("SKILLHUB_SERVE_PORT", "4173")),
        help="端口(默认 4173,可用环境变量 SKILLHUB_SERVE_PORT 覆盖)",
    )
    serve_p.add_argument("--project", type=Path, help="建议关联的本机项目，须在页面确认")
    serve_p.add_argument("--practice", action="store_true", help="使用独立练习环境和示例来源")
    serve_p.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")

    recommend_p = sub.add_parser(
        "recommend-install", help="推荐 Project/Profile/Global/Plugin 安装范围"
    )
    recommend_p.add_argument("skill_path", type=Path)
    recommend_p.add_argument("--project", type=Path, required=True)
    recommend_p.add_argument("--runtime-required", action="store_true", default=None)
    recommend_p.add_argument("--json", action="store_true")

    plan_p = sub.add_parser("install-plan", help="生成不可变安装变更计划")
    plan_p.add_argument("skill_path", type=Path)
    plan_p.add_argument("--project", type=Path, required=True)
    plan_p.add_argument(
        "--scope", choices=["project", "profile", "global"], default="project"
    )
    plan_p.add_argument("--profile", default=None)
    plan_p.add_argument("--json", action="store_true")

    install_p = sub.add_parser("install", help="确认并应用已生成的安装计划")
    install_p.add_argument("--plan", required=True, dest="plan_id")
    install_p.add_argument("--apply", action="store_true", help="明确批准并执行")
    install_p.add_argument(
        "--confirm-global", action="store_true", help="额外确认 Global 影响"
    )
    install_p.add_argument("--json", action="store_true")

    verify_p = sub.add_parser("verify", help="按操作记录验证安装结果")
    verify_p.add_argument("--record", required=True, dest="record_id")
    verify_p.add_argument("--json", action="store_true")

    undo_p = sub.add_parser("undo", help="只撤销某次操作记录拥有且未漂移的入口")
    undo_p.add_argument("--record", required=True, dest="record_id")
    undo_p.add_argument("--apply", action="store_true", help="明确批准撤销")
    undo_p.add_argument("--json", action="store_true")

    inventory_p = sub.add_parser(
        "inventory", help="查看本机登记、Profile 和项目 Skill 状态"
    )
    inventory_p.add_argument("--project", type=Path, default=None)
    inventory_p.add_argument("--json", action="store_true")

    report_p = sub.add_parser("report", help="生成只读 Skill 检测报告")
    report_p.add_argument("--project", type=Path, default=None)
    report_p.add_argument("--json", action="store_true")

    sync_p = sub.add_parser("sync-plan", help="预览 Profile 批量同步，只补齐缺失入口")
    sync_p.add_argument("--profile", required=True)
    sync_p.add_argument("--project", type=Path, required=True)
    sync_p.add_argument("--json", action="store_true")

    sub.add_parser("init", help="初始化个人配置，保留已有文件")
    inspect_p = sub.add_parser("inspect", aliases=["open"], help="只读资产工作台，独立于安装管理服务")
    inspect_p.add_argument("--project", type=Path, help="允许查看的项目目录")
    inspect_p.add_argument("--port", type=int, default=int(os.environ.get("SKILLHUB_INSPECT_PORT", "4174")))
    inspect_p.add_argument("--no-browser", action="store_true")
    inspect_p.add_argument("--json", action="store_true", help="直接输出本机盘点数据，不启动服务")
    inspect_p.add_argument("--plugins", action="store_true", help="JSON 模式观察 Claude Code 插件")
    inspect_p.add_argument("--demo", action="store_true", help="打开教学样例或输出演示 JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    from .bootstrap import config_root, initialize

    root = config_root(args.root, args.cmd)
    if args.cmd == "init":
        try:
            created = initialize(root)
        except (OSError, ValueError) as exc:
            raise SystemExit(f"初始化失败，请核对配置目录。{exc}") from exc
        print(f"配置目录 {root}，新增 {len(created)} 个文件，已有文件保留。")
        return 0

    if args.cmd in ("inspect", "open"):
        from .inspector import demo_report, inspect_skills
        from .inspector_http import serve_inspector

        if args.json:
            project = args.project.expanduser() if args.project else None
            try:
                data = demo_report() if args.demo else inspect_skills(root, project, plugins=args.plugins)
            except ValueError as exc:
                raise SystemExit(str(exc)) from exc
            print(json.dumps(data, ensure_ascii=False, indent=2))
            return int(data["status"] == "failed")
        if args.plugins:
            parser.error("--plugins 仅用于 --json，网页请直接选择范围")
        serve_inspector(root, args.project, args.port, not args.no_browser, demo=args.demo)
        return 0
    if args.cmd == "list":
        if args.profiles:
            list_all_profiles(root)
        else:
            list_skills(root)
        return 0
    if args.cmd == "apply":
        profile = load_profile(root, args.profile)
        project = args.project.expanduser().resolve()
        apply_profile(root, profile, project, dry_run=args.dry_run)
        if not args.dry_run and not args.no_track:
            record_apply(root, project, profile.name, now_stamp())
        return 0
    if args.cmd == "doctor":
        return doctor(root, args.project.expanduser().resolve())
    if args.cmd == "doctor-install":
        from .install_audit import audit_install, format_json, format_text
        result = audit_install(root, args.project.expanduser().resolve(), profile_name=args.profile)
        print(format_json(result) if args.json else format_text(result))
        return result.exit_code()
    if args.cmd == "doctor-global":
        from .install_audit import audit_install, format_json, format_text
        result = audit_install(root, Path.home(), profile_name=None, adapter_name=args.adapter)
        print(format_json(result) if args.json else format_text(result))
        return result.exit_code()
    if args.cmd == "diff":
        profile = load_profile(root, args.profile)
        return diff_profile(root, profile, args.project.expanduser().resolve())
    if args.cmd == "status":
        return status(root, board_path=args.board)
    if args.cmd == "forget":
        return forget(root, args.project.expanduser().resolve())
    if args.cmd == "serve":
        # 延迟导入:serve.py 顶层会 import 本模块,放到函数内避免循环导入
        from .serve import serve

        from .studio import practice_paths

        if args.host not in ("127.0.0.1","localhost"):
            parser.error("管理工作台只允许监听本机。")
        if args.practice and (args.project or args.root):
            parser.error("练习模式有独立目录，请不要指定 --root 或 --project。")
        project = (args.project or Path.cwd()).expanduser().resolve()
        try:
            if args.practice:
                root, project = practice_paths()
            initialize(root)
        except (OSError, ValueError) as exc:
            raise SystemExit(f"请检查本机配置目录：{exc}") from exc
        serve(root, host="127.0.0.1", port=args.port, open_browser=not args.no_browser,
              practice=args.practice, project=project)
        return 0
    if args.cmd == "recommend-install":
        from .install_planner import format_recommendation, recommend_install_scope

        value = recommend_install_scope(
            root, args.skill_path, args.project, runtime_required=args.runtime_required
        )
        _json_or_text(value, format_recommendation(value), args.json)
        return 0
    if args.cmd == "sync-plan":
        from .install_planner import create_install_plan, format_install_plan

        value = create_install_plan(root, root, args.project, scope="profile", profile_name=args.profile)
        _json_or_text(value, format_install_plan(value), args.json)
        return 0 if not value.conflicts else 1
    if args.cmd == "install-plan":
        from .install_planner import create_install_plan, format_install_plan

        plan = create_install_plan(
            root,
            args.skill_path,
            args.project,
            scope=args.scope,
            profile_name=args.profile,
        )
        _json_or_text(plan, format_install_plan(plan), args.json)
        return 0
    if args.cmd == "install":
        from .install_planner import apply_install_plan

        record = apply_install_plan(
            root, args.plan_id, approved=args.apply, global_approved=args.confirm_global
        )
        _json_or_text(
            record,
            f"安装完成并验证。\n操作记录:{record.id}\n可用 skillhub undo --record {record.id} --apply 撤销本次安装。",
            args.json,
        )
        return 0
    if args.cmd == "verify":
        from .install_planner import verify_change_record

        value = verify_change_record(root, args.record_id)
        _json_or_text(
            value,
            f"验证状态:{value.status}\n可安全撤销:{'是' if value.undo_available else '否'}",
            args.json,
        )
        return 0 if value.status == "verified" else 1
    if args.cmd == "undo":
        if not args.apply:
            raise SystemExit("撤销尚未获得明确批准;确认后加 --apply。")
        from .install_planner import undo_change_record

        record = undo_change_record(root, args.record_id)
        _json_or_text(record, f"已撤销本次安装。\n操作记录:{record.id}", args.json)
        return 0
    if args.cmd == "inventory":
        report = inventory_report(root, args.project)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"已登记 Skill:{len(report['registered_skills'])}")
            print(f"Profile:{len(report['profiles'])}")
            print(f"已跟踪项目:{len(report['tracked_projects'])}")
            print(f"Global 可见入口:{report['summary']['global']}")
            if args.project:
                print(f"当前项目可见入口:{report['summary']['project']}")
            print(f"Direct/手动入口:{report['summary']['direct']}")
            print(f"Broken 入口:{report['summary']['broken']}")
        return 0
    if args.cmd == "report":
        from .report import build_report, format_report_text

        report = build_report(root, args.project)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(format_report_text(report))
        return 0
    parser.error("未知命令")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
