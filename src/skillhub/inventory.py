"""Read-only local Skill inventory shared by CLI and Workbench."""

from __future__ import annotations

from . import fslinks

from pathlib import Path
from typing import Any

from .config import list_profiles, load_adapter, load_registry, load_state


def _profile_map(root: Path) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for profile in list_profiles(root):
        for key in profile.enable:
            mapping.setdefault(key, []).append(profile.name)
    return mapping


def _scan_entrypoint(
    entrypoint: Path,
    *,
    scope: str,
    adapter_name: str,
    source_to_key: dict[Path, str],
    profiles_by_key: dict[str, list[str]],
) -> list[dict[str, Any]]:
    if not entrypoint.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for item in sorted(entrypoint.iterdir(), key=lambda value: value.name.lower()):
        is_link = fslinks.is_link(item)
        broken = is_link and not item.exists()
        resolved = item.resolve() if item.exists() else None
        key = source_to_key.get(resolved) if resolved else None
        if broken:
            classification = "broken"
        elif key:
            classification = "profile-managed" if profiles_by_key.get(key) else "registered-direct"
        elif item.is_dir() and (item / "SKILL.md").is_file():
            classification = "direct"
        else:
            classification = "unknown"
        entries.append(
            {
                "scope": scope,
                "adapter": adapter_name,
                "name": item.name,
                "path": str(item),
                "kind": "symlink" if is_link else "directory" if item.is_dir() else "file",
                "target": str(resolved) if resolved else None,
                "classification": classification,
                "registry_key": key,
                "profiles": profiles_by_key.get(key, []) if key else [],
            }
        )
    return entries


def build_inventory(
    root: Path,
    project: Path | None = None,
    *,
    home: Path | None = None,
) -> dict[str, Any]:
    """Scan registered sources plus global/current-project adapter entrypoints."""
    registry = load_registry(root)
    profiles_by_key = _profile_map(root)
    source_to_key = {skill.source.expanduser().resolve(): key for key, skill in registry.items()}
    home = (home or Path.home()).expanduser().resolve()
    project = project.expanduser().resolve() if project else None
    adapter_names = sorted(path.stem for path in (root / "adapters").glob("*.yaml"))

    exposures: list[dict[str, Any]] = []
    for adapter_name in adapter_names:
        adapter = load_adapter(root, adapter_name)
        exposures.extend(
            _scan_entrypoint(
                home / adapter.entrypoint,
                scope="global",
                adapter_name=adapter_name,
                source_to_key=source_to_key,
                profiles_by_key=profiles_by_key,
            )
        )
        if project and project != home:
            exposures.extend(
                _scan_entrypoint(
                    project / adapter.entrypoint,
                    scope="project",
                    adapter_name=adapter_name,
                    source_to_key=source_to_key,
                    profiles_by_key=profiles_by_key,
                )
            )

    return {
        "registered_skills": [
            {
                "key": key,
                "display_name": skill.display_name,
                "source": str(skill.source),
                "source_exists": skill.source.is_dir(),
                "profiles": profiles_by_key.get(key, []),
            }
            for key, skill in sorted(registry.items())
        ],
        "profiles": [
            {"name": profile.name, "skills": profile.enable, "adapters": profile.adapters}
            for profile in list_profiles(root)
        ],
        "tracked_projects": load_state(root).get("projects") or {},
        "scan_roots": {"global": str(home), "project": str(project) if project else None},
        "exposures": exposures,
        "summary": {
            "global": sum(item["scope"] == "global" for item in exposures),
            "project": sum(item["scope"] == "project" for item in exposures),
            "direct": sum(item["classification"] == "direct" for item in exposures),
            "broken": sum(item["classification"] == "broken" for item in exposures),
        },
    }
