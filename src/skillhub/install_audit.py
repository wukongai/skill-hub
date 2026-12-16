"""安装暴露审计：只检查 Hub 的 registry/profile/adapter 与真实入口。"""

from __future__ import annotations

from . import fslinks

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config import load_adapter, load_profile, load_registry


@dataclass(frozen=True)
class InstallAuditIssue:
    rule_id: str
    level: str
    path: str
    message: str
    hint: str


@dataclass(frozen=True)
class InstallAuditResult:
    target: str
    profile: str | None
    issues: list[InstallAuditIssue]
    visible_count: int

    @property
    def fail_count(self) -> int:
        return sum(issue.level == "FAIL" for issue in self.issues)

    @property
    def warn_count(self) -> int:
        return sum(issue.level == "WARN" for issue in self.issues)

    def exit_code(self) -> int:
        return 1 if self.fail_count else 0


def audit_install(root: Path, project: Path, profile_name: str | None = None, adapter_name: str | None = None) -> InstallAuditResult:
    registry = load_registry(root)
    source_to_key = {skill.source.expanduser().resolve(): key for key, skill in registry.items()}
    if profile_name:
        profile = load_profile(root, profile_name)
        adapter_names = profile.adapters
        enabled = set(profile.enable)
    else:
        profile = None
        adapter_names = [adapter_name] if adapter_name else sorted(path.stem for path in (root / "adapters").glob("*.yaml"))
        enabled = set()

    issues: list[InstallAuditIssue] = []
    visible: list[tuple[Path, Path | None, str]] = []
    for adapter_name in adapter_names:
        adapter = load_adapter(root, adapter_name)
        entrypoint = project / adapter.entrypoint
        if not entrypoint.is_dir():
            continue
        for item in sorted(entrypoint.iterdir()):
            target = item.resolve() if item.exists() else None
            visible.append((item, target, adapter_name))

    if profile is not None:
        for adapter_name in adapter_names:
            adapter = load_adapter(root, adapter_name)
            for key in enabled:
                if key not in registry:
                    issues.append(InstallAuditIssue("INSTALL000", "FAIL", str(root / "profiles" / f"{profile_name}.yaml"), f"profile references unknown registry key: {key}", "修复 profile enable 或 registry.yaml。"))
                    continue
                dest = project / adapter.entrypoint / registry[key].display_name
                if not (fslinks.is_link(dest) and dest.exists() and dest.resolve() == registry[key].source.expanduser().resolve()):
                    issues.append(InstallAuditIssue("INSTALL001", "FAIL", str(dest), "profile-managed skill is missing or points to the wrong source", "运行 skillhub apply 或修正 registry/profile。"))

    descriptions: dict[str, list[Path]] = {}
    for item, target, _adapter in visible:
        if fslinks.is_link(item) and not item.exists():
            issues.append(InstallAuditIssue("INSTALL002", "FAIL", str(item), "broken skill symlink", "移除断链或恢复 source。")); continue
        if target is None:
            issues.append(InstallAuditIssue("INSTALL003", "WARN", str(item), "unreadable or non-symlink entry is outside profile tracking", "登记 source 或明确保留项目内 direct entry。")); continue
        key = source_to_key.get(target)
        if key is None:
            issues.append(InstallAuditIssue("INSTALL004", "WARN", str(item), "direct/manual entry is outside registry tracking", "登记、归档或记录项目内例外。"))
        elif profile is not None and key not in enabled:
            issues.append(InstallAuditIssue("INSTALL005", "WARN", str(item), f"registered skill '{key}' is not enabled by profile '{profile_name}'", "移除额外入口或加入目标 profile。"))
        if "stages" in target.parts or "workflows" in target.parts:
            issues.append(InstallAuditIssue("INSTALL006", "WARN", str(item), "internal workflow directory exposed as top-level entry", "只暴露根 source，内部步骤留在 source 内。"))
        skill_md = target / "SKILL.md"
        if skill_md.is_file():
            try:
                text = skill_md.read_text(encoding="utf-8")
            except OSError:
                text = ""
            if text:
                first = text.split("\n", 8)
                description = next((line for line in first if line.lower().startswith("description:")), "").strip().lower()
                if description:
                    descriptions.setdefault(description, []).append(item)

    for desc, paths in descriptions.items():
        if len(paths) > 1:
            issues.append(InstallAuditIssue("INSTALL008", "WARN", str(paths[0]), f"{len(paths)} installed entries share the same description", "检查重复暴露或旧/新 source 重叠。"))

    if project == Path.home() and len(visible) > 12:
        issues.append(InstallAuditIssue("INSTALL009", "WARN", str(project), f"global exposure includes {len(visible)} visible entries", "收敛全局范围，优先使用项目 profile。"))

    return InstallAuditResult(str(project), profile_name, issues, len(visible))


def format_text(result: InstallAuditResult) -> str:
    lines = ["Install exposure audit:", f"Target: {result.target}", f"Profile: {result.profile or '(all adapters)'}", f"Visible: {result.visible_count}"]
    lines.extend(f"- {i.level} {i.rule_id}: {i.path}: {i.message}\n  hint: {i.hint}" for i in result.issues)
    lines.append(f"{result.fail_count} fail, {result.warn_count} warn")
    return "\n".join(lines)


def format_json(result: InstallAuditResult) -> str:
    return json.dumps({"target": result.target, "profile": result.profile, "visible_count": result.visible_count, "failures": result.fail_count, "warnings": result.warn_count, "issues": [asdict(issue) for issue in result.issues]}, ensure_ascii=False, indent=2)
