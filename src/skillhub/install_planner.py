"""Explainable install-scope recommendation and preview-first symlink plans."""

from __future__ import annotations

from . import fslinks

import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from .config import list_profiles, load_adapter, load_profile, load_registry, load_state, load_yaml, save_state
from .state import (
    ChangeRecord,
    InstallAction,
    InstallPlan,
    InstallRecommendation,
    VerificationRecord,
    fingerprint_path,
    load_change_record,
    load_install_plan,
    new_id,
    now_iso,
    payload_hash,
    save_change_record,
    save_install_plan,
    save_verification_record,
)


BROAD_RE = re.compile(r"\b(anything|everything|all tasks|all files)\b|任意|所有|各种|任何", re.I)
SIDE_EFFECT_RE = re.compile(r"\b(apply|sync|publish|delete|write|upload|send)\b|同步|发布|删除|写入|上传|发送", re.I)
RUNTIME_RE = re.compile(r"\b(mcp|plugin|browser|oauth|runtime|api key|provider)\b|插件|浏览器|鉴权", re.I)


def _skill_meta(skill_dir: Path) -> tuple[str, str]:
    path = skill_dir / "SKILL.md"
    if not path.is_file():
        raise SystemExit(f"Skill 目录缺少 SKILL.md:{skill_dir}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SystemExit(f"无法读取 {path}:{exc}") from exc
    data: dict[str, Any] = {}
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end >= 0:
            try:
                loaded = yaml.safe_load(text[4:end]) or {}
                data = loaded if isinstance(loaded, dict) else {}
            except yaml.YAMLError:
                data = {}
    return str(data.get("name") or skill_dir.name), str(data.get("description") or "")


def _registered_key(root: Path, skill_path: Path) -> str | None:
    resolved = skill_path.expanduser().resolve()
    for key, skill in load_registry(root).items():
        if skill.source.expanduser().resolve() == resolved:
            return key
    return None


def _declared_archived(skill_path: Path) -> bool:
    if any(part.lower() in {"archive", "archived", "deprecated", "retired"} for part in skill_path.parts):
        return True
    contract = skill_path / "skill.contract.yaml"
    if not contract.is_file():
        return False
    try:
        value = yaml.safe_load(contract.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeError, yaml.YAMLError):
        return False
    return isinstance(value, dict) and str(value.get("status") or "").lower() in {
        "archived",
        "deprecated",
        "retired",
    }


def _profiles_for_key(root: Path, key: str | None) -> list[str]:
    if not key:
        return []
    return [profile.name for profile in list_profiles(root) if key in profile.enable]


def _usage_count(root: Path, key: str | None) -> int:
    if not key:
        return 0
    count = 0
    for entry in (load_state(root).get("projects") or {}).values():
        profile_names = entry.get("profiles") or []
        for name in profile_names:
            try:
                profile = load_profile(root, name)
            except SystemExit:
                continue
            if key in profile.enable:
                count += 1
                break
    return count


def _adapter_names(root: Path) -> list[str]:
    return sorted(path.stem for path in (root / "adapters").glob("*.yaml"))


def recommend_install_scope(
    root: Path,
    skill_path: Path,
    project: Path,
    *,
    runtime_required: bool | None = None,
) -> InstallRecommendation:
    skill_path = skill_path.expanduser().resolve()
    project = project.expanduser().resolve()
    name, description = _skill_meta(skill_path)
    key = _registered_key(root, skill_path)
    profiles = _profiles_for_key(root, key)
    usage_count = _usage_count(root, key)
    side_effect = bool(SIDE_EFFECT_RE.search(description + "\n" + (skill_path / "SKILL.md").read_text(encoding="utf-8")))
    broad = bool(BROAD_RE.search(description))
    runtime = bool(runtime_required) if runtime_required is not None else bool(RUNTIME_RE.search(description))
    archived = _declared_archived(skill_path)
    overlaps = []
    for candidate_key, candidate in load_registry(root).items():
        if candidate_key == key:
            continue
        haystack = f"{candidate.display_name} {candidate.category} {candidate.package}".lower()
        if name.lower() in haystack or (description and description.lower() in haystack):
            overlaps.append({"key": candidate_key, "display_name": candidate.display_name, "reason": "registry metadata overlap"})

    reasons: list[str] = []
    why_not_global: list[str] = []
    limitations: list[str] = []
    security_gate = "pass"

    if archived:
        scope = "archive"
        profile = None
        reasons.append("Skill 已声明为 archived/deprecated/retired,不应继续进入正常路由。")
    elif runtime:
        scope = "plugin"
        profile = None
        reasons.append("能力依赖 Plugin/MCP/鉴权/runtime,应由运行时提供而不是普通目录链接。")
    elif usage_count >= 3 and not broad and not side_effect and not overlaps:
        scope = "global"
        profile = None
        reasons.append(f"本机已有 {usage_count} 个项目使用,且 registry/profile 暴露风险可控。")
    elif profiles:
        scope = "profile"
        profile = profiles[0]
        reasons.append(f"Skill 已由 {profile} Profile 管理,继续使用可复现的 Profile 暴露。")
    else:
        scope = "project"
        profile = None
        reasons.append("缺少足够跨项目证据,默认只安装到当前项目。")

    if broad:
        why_not_global.append("description 触发范围偏宽,Global 会增加误触发。")
    if side_effect:
        why_not_global.append("包含写入或外部副作用,应限制在明确项目/Profile。")
    if overlaps:
        why_not_global.append("发现可能重叠的已登记 Skill,需要先确认边界。")
    if usage_count < 3:
        why_not_global.append(f"当前只有 {usage_count} 个已登记项目使用,不足以证明多数项目都需要。")
    if not key:
        limitations.append("该 Skill 尚未进入 registry,使用频率和 Profile 证据有限。")

    return InstallRecommendation(
        id=new_id("recommend"),
        skill_path=str(skill_path),
        project=str(project),
        recommended_scope=scope,
        recommended_profile=profile,
        confidence="high" if scope in {"archive", "plugin", "profile"} else "medium",
        reasons=reasons,
        why_not_global=why_not_global,
        conflicts=overlaps,
        route_cost={
            "new_entries": len(_adapter_names(root)),
            "broad_trigger_risk": broad,
            "duplicate_candidates": [item["key"] for item in overlaps],
            "registered_project_usage": usage_count,
        },
        security_gate=security_gate,
        limitations=limitations,
    )


def _action_for(adapter: str, source: Path, destination: Path) -> InstallAction:
    if destination == source and not fslinks.is_link(destination):
        return InstallAction(adapter, str(source), str(destination), "keep",
                             "此处为原始目录，保留原件。", "source", "source")
    if fslinks.is_link(destination) and destination.exists() and destination.resolve() == source.resolve():
        state = f"symlink:{source}"
        return InstallAction(adapter, str(source), str(destination), "keep", "入口已正确指向 source。", state, state)
    if destination.exists() or fslinks.is_link(destination):
        return InstallAction(
            adapter,
            str(source),
            str(destination),
            "conflict",
            "目标已存在且不属于本计划。",
            "occupied",
            "unchanged",
        )
    return InstallAction(
        adapter,
        str(source),
        str(destination),
        "create",
        "创建可复现的 Skill symlink 入口。",
        "missing",
        f"symlink:{source}",
    )


def create_install_plan(
    root: Path,
    skill_path: Path,
    project: Path,
    *,
    scope: str = "project",
    profile_name: str | None = None,
    direct_key: str | None = None,
    adapter_names: list[str] | None = None,
) -> InstallPlan:
    if scope not in {"project", "profile", "global"}:
        raise SystemExit("InstallPlan 首期只执行 project/profile/global;Plugin 需要独立 runtime 管理。")
    project = project.expanduser().resolve()
    if scope != "profile" and profile_name:
        raise SystemExit("--profile 只能与 profile 范围一起使用。")
    if not project.is_dir():
        raise SystemExit("请选择已存在的项目目录。")
    if project == Path.home().resolve() and scope == "project":
        raise SystemExit("全局安装请使用 global 范围。")

    pairs: list[tuple[str, Path, str]] = []
    if scope == "profile":
        if not profile_name:
            raise SystemExit("profile scope 必须提供 --profile")
        if profile_name not in {p.stem for p in (root / "profiles").glob("*.yaml")}:
            raise SystemExit("请选择现有 Profile。")
        profile = load_profile(root, profile_name)
        registry = load_registry(root)
        for adapter_name in profile.adapters:
            for key in profile.enable:
                if key not in registry:
                    raise SystemExit(f"Profile {profile_name} 引用了未知 Skill:{key}")
                pairs.append((adapter_name, registry[key].source.expanduser().resolve(), registry[key].display_name))
    elif direct_key is not None:
        skill = load_registry(root).get(direct_key)
        if skill is None or not adapter_names or skill.source.resolve() != skill_path.resolve():
            raise SystemExit("无效的单项分发来源。")
        for agent in adapter_names:
            pairs.append((agent, skill.source.resolve(), skill.display_name))
    else:
        source = skill_path.expanduser().resolve()
        name, _ = _skill_meta(source)
        registry = load_registry(root)
        key = _registered_key(root, source)
        display = registry[key].display_name if key else name
        for adapter_name in _adapter_names(root):
            pairs.append((adapter_name, source, display))

    actions: list[InstallAction] = []
    from . import agents as hosts
    known = set(_adapter_names(root))
    if profile_name or direct_key:
        known.update(hosts.supported("global" if scope=="global" else "project"))
    destinations = set()
    shared_destinations = {}
    if not pairs:
        raise SystemExit("没有可同步的入口，请检查配置。")
    for adapter_name, source, display_name in pairs:
        if adapter_name not in known or not (source / "SKILL.md").is_file():
            raise SystemExit(f"请检查 Adapter 和 Skill 来源：{adapter_name} / {source}")
        if not display_name or Path(display_name).name != display_name or display_name in (".", ".."):
            raise SystemExit("入口名称必须为单个目录名。")
        if (direct_key or profile_name) and adapter_name in hosts.NAMES:
            relative = hosts.install_dir(root, adapter_name, "global" if scope=="global" else "project")
        else:
            relative = load_adapter(root, adapter_name).entrypoint
        destination = project / relative / display_name
        if scope!="global" and relative.as_posix()==".agents/skills" and adapter_name in ("codex","antigravity"):
            same=(source,destination)
            if same in shared_destinations and shared_destinations[same]!=adapter_name:
                continue
            shared_destinations[same]=adapter_name
        if (relative.is_absolute() or ".." in relative.parts
                or not relative.parts or destination.parent.resolve() != destination.parent
                or destination in destinations):
            raise SystemExit(f"入口越界、重名或父目录为链接：{destination}")
        destinations.add(destination)
        actions.append(_action_for(adapter_name, source, destination))

    source_fingerprints = {str(Path(action.source)): fingerprint_path(Path(action.source)) for action in actions}
    if profile_name or direct_key:
        config_paths = [root / "registry.yaml"]
        if profile_name:
            config_paths.append(root / "profiles" / f"{profile_name}.yaml")
        config_paths.extend(root / "adapters" / f"{a.adapter}.yaml" for a in actions)
        for config in set(config_paths):
            source_fingerprints[str(config.resolve())] = fingerprint_path(config.resolve())
    target_fingerprints = {str(Path(action.destination)): fingerprint_path(Path(action.destination)) for action in actions}
    conflicts = [action.destination for action in actions if action.action == "conflict"]
    security_gate = "pass"

    plan = InstallPlan(
        id=new_id("install"),
        scope=scope,
        project=str(project),
        profile=profile_name,
        actions=actions,
        conflicts=conflicts,
        security_gate=security_gate,
        source_fingerprints=source_fingerprints,
        target_fingerprints=target_fingerprints,
        rollback_summary="只撤销本次创建且仍指向同一 source 的链接,不删除未知文件。",
        verification_commands=[f"skillhub doctor --project {project}"],
        requires_global_approval=scope == "global" or project == Path.home().resolve(),
    )
    if direct_key:
        plan.approval["direct_key"] = direct_key
    plan.plan_hash = payload_hash(asdict(plan), exclude={"plan_hash", "approval"})
    save_install_plan(root, plan)
    return plan


def _validate_plan_current(plan: InstallPlan) -> None:
    if plan.plan_hash != payload_hash(asdict(plan), exclude={"plan_hash", "approval"}):
        raise SystemExit("安装计划内容已被修改,请重新生成。")
    for path, expected in plan.source_fingerprints.items():
        if fingerprint_path(Path(path)) != expected:
            raise SystemExit(f"安装计划已过期:Skill source 发生变化:{path}")
    for action in plan.actions:
        parent = Path(action.destination).parent
        if parent.resolve() != parent or not parent.is_relative_to(Path(plan.project)):
            raise SystemExit("安装计划已过期，入口父目录发生变化。")
    for path, expected in plan.target_fingerprints.items():
        if fingerprint_path(Path(path)) != expected:
            raise SystemExit(f"安装计划已过期:目标入口发生变化:{path}")


def _ledger(root: Path) -> dict:
    # Mutation must not treat a corrupt ledger as an empty one.
    path = root / "state.yaml"
    state = load_yaml(path) if path.exists() else {"projects": {}}
    if not isinstance(state, dict) or not isinstance(state.get("projects"), dict):
        raise SystemExit("台账格式错误，请先修复后再试。")
    return state


def _assignment_matches(root: Path, record: ChangeRecord) -> bool:
    return (not record.assignment or
            _ledger(root)["projects"].get(record.project) == record.assignment["after"])


def apply_install_plan(
    root: Path,
    plan_id: str,
    *,
    approved: bool,
    global_approved: bool = False,
    approval_source: str = "explicit_cli_apply",
) -> ChangeRecord:
    if not approved:
        raise SystemExit("尚未记录明确批准,没有执行任何安装。")
    plan = load_install_plan(root, plan_id)
    _validate_plan_current(plan)
    if plan.requires_global_approval and not global_approved:
        raise SystemExit("这是 Global 安装,需要额外确认 Global 影响。")
    if plan.security_gate != "pass":
        raise SystemExit("安装计划被 Doctor hard gate 阻断,没有执行任何变更。")
    if plan.conflicts:
        raise SystemExit("安装计划存在真实文件或未知入口冲突,没有执行任何变更。")

    assignment = None
    if plan.profile:
        ledger = _ledger(root)
        before = ledger["projects"].get(plan.project)
        if before is not None and (not isinstance(before, dict) or not isinstance(before.get("profiles"), list)):
            raise SystemExit("项目分配记录无效，请先检查台账。")
        profiles = list((before or {}).get("profiles", []))
        if plan.profile not in profiles:
            profiles.append(plan.profile)
        after = dict(before or {}, profiles=profiles, last_apply=now_iso(), plan_id=plan.id)
        assignment = {"before": before, "after": after}

    plan.approval = {
        "status": "approved",
        "source": approval_source,
        "approved_at": now_iso(),
        "global_approved": global_approved,
    }
    save_install_plan(root, plan)

    created: list[dict[str, str]] = []
    unchanged: list[dict[str, str]] = []
    try:
        for action in plan.actions:
            destination = Path(action.destination)
            source = Path(action.source)
            if action.action == "keep":
                unchanged.append({"path": str(destination), "source": str(source)})
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            kind = fslinks.create(destination, source)
            created.append({"path": str(destination), "source": str(source)})
            if kind == "junction":
                created[-1]["link_type"] = kind
        if assignment:
            current = _ledger(root)
            if current["projects"].get(plan.project) != before:
                raise SystemExit("项目台账已变化，请重新预览。")
            current["projects"][plan.project] = after
            save_state(root, current)
        return _commit_record(root, plan, assignment, created, unchanged)
    except BaseException:
        for item in reversed(created):
            path = Path(item["path"])
            if (path.parent.resolve()==path.parent and fslinks.is_link(path)
                    and fslinks.matches(path, item["source"], item.get("link_type", "symlink"))):
                fslinks.remove(path, item["source"], item.get("link_type", "symlink"))
        if assignment:
            current=_ledger(root)
            if current["projects"].get(plan.project)==assignment["after"]:
                if before is None:
                    current["projects"].pop(plan.project)
                else:
                    current["projects"][plan.project]=before
                save_state(root,current)
        raise


def _commit_record(root, plan, assignment, created, unchanged):
    checks = []
    for item in created + unchanged:
        path = Path(item["path"])
        ok = (path.parent.resolve() == path.parent and (fslinks.is_link(path) or (item in unchanged and path == Path(item["source"])))
              and (path / "SKILL.md").is_file() and path.resolve() == Path(item["source"]).resolve())
        checks.append({"path": str(path), "ok": ok})
    status = "verified" if all(check["ok"] for check in checks) else "verification_failed"
    record = ChangeRecord(
        id=new_id("change"),
        assignment=assignment,
        plan_id=plan.id,
        plan_hash=plan.plan_hash,
        project=plan.project,
        scope=plan.scope,
        created=created,
        unchanged=unchanged,
        status=status,
        warnings=[],
        verification={"status": status, "checks": checks},
    )
    verification = VerificationRecord(
        id=new_id("verify"),
        change_record_id=record.id,
        status="verified" if status == "verified" else "drifted",
        checks=checks,
        warnings=[] if status == "verified" else ["安装后的自动验证未通过。"],
        undo_available=status == "verified" and bool(created or assignment),
    )
    save_verification_record(root, verification)
    record.verification["record_id"] = verification.id
    save_change_record(root, record)
    return record


def verify_change_record(root: Path, record_id: str) -> VerificationRecord:
    record = load_change_record(root, record_id)
    checks: list[dict[str, Any]] = []
    for item in record.created + record.unchanged:
        path = Path(item["path"])
        ok = (path.parent.resolve() == path.parent and (fslinks.is_link(path) or (item in record.unchanged and path == Path(item["source"])))
              and (path / "SKILL.md").is_file() and path.resolve() == Path(item["source"]).resolve())
        if item in record.created:
            ok = ok and fslinks.matches(path, item["source"], item.get("link_type", "symlink"))
        checks.append({"path": str(path), "source": item["source"], "ok": ok})
    if record.created and not record.rolled_back_at:
        from .state import list_change_records
        paths = {item["path"] for item in record.created}
        for other in list_change_records(root):
            if other.id == record.id or other.rolled_back_at or not (other.created or other.assignment):
                continue
            for item in other.unchanged:
                if item["path"] in paths:
                    checks.append({"path": item["path"], "ok": False,
                                   "reason": "另一次分发仍在使用该入口，请先核验 " + other.id})
    if record.assignment:
        checks.append({"path": str(root / "state.yaml"), "ok": _assignment_matches(root, record)})
    status = "verified" if checks and all(item["ok"] for item in checks) else "drifted"
    verification = VerificationRecord(
        id=new_id("verify"),
        change_record_id=record.id,
        status=status,
        checks=checks,
        warnings=[] if status == "verified" else ["部分入口已变化,不能直接按旧记录撤销。"],
        undo_available=status == "verified" and bool(record.created or record.assignment) and not record.rolled_back_at,
    )
    save_verification_record(root, verification)
    return verification


def undo_change_record(root: Path, record_id: str) -> ChangeRecord:
    record = load_change_record(root, record_id)
    if record.rolled_back_at:
        return record
    verification = verify_change_record(root, record_id)
    if not verification.undo_available:
        raise SystemExit("操作记录已漂移或没有本次创建的入口,不能安全撤销。")
    removed = []
    try:
        for item in reversed(record.created):
            path = Path(item["path"])
            if not (path.parent.resolve() == path.parent and fslinks.is_link(path)
                    and fslinks.matches(path, item["source"], item.get("link_type", "symlink"))):
                raise SystemExit(f"入口已变化，停止撤销：{path}")
            fslinks.remove(path, item["source"], item.get("link_type", "symlink"))
            removed.append(item)
        if record.assignment:
            state = _ledger(root)
            if state["projects"].get(record.project) != record.assignment["after"]:
                raise SystemExit("撤销过程中台账发生变化。")
            previous = record.assignment["before"]
            if previous is None:
                del state["projects"][record.project]
            else:
                state["projects"][record.project] = previous
            save_state(root, state)
        record.status = "rolled_back"
        record.rolled_back_at = now_iso()
        save_change_record(root, record)
    except BaseException:
        for item in removed:
            path = Path(item["path"])
            if path.parent.resolve() == path.parent and not path.exists() and not fslinks.is_link(path):
                fslinks.create(path, item["source"])
        if record.assignment:
            current = _ledger(root)
            if current["projects"].get(record.project)==record.assignment["before"]:
                current["projects"][record.project]=record.assignment["after"]
                save_state(root,current)
        raise
    return record


def format_recommendation(value: InstallRecommendation) -> str:
    labels = {
        "project": "当前项目",
        "profile": f"Profile {value.recommended_profile}",
        "global": "全局",
        "plugin": "Plugin/runtime",
        "direct": "项目内实验",
        "archive": "归档",
    }
    lines = [f"推荐安装范围:{labels.get(value.recommended_scope, value.recommended_scope)}", f"置信度:{value.confidence}", ""]
    lines.append("为什么:")
    lines.extend(f"- {reason}" for reason in value.reasons)
    if value.why_not_global:
        lines.extend(["", "为什么不建议全局:"])
        lines.extend(f"- {reason}" for reason in value.why_not_global)
    return "\n".join(lines)


def format_install_plan(plan: InstallPlan) -> str:
    lines = [f"变更计划:{plan.id}", f"范围:{plan.scope}", f"目标:{plan.project}", "", "将发生:"]
    for action in plan.actions:
        prefix = {"create": "+", "keep": "=", "conflict": "!"}[action.action]
        lines.append(f"{prefix} {action.destination} -> {action.source} ({action.reason})")
    lines.extend(["", f"撤销:{plan.rollback_summary}", "", "尚未执行。确认后才会应用这份计划。"])
    return "\n".join(lines)
