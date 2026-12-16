"""Hub-only persisted state contracts for install/apply/verify/undo."""

from __future__ import annotations

from . import fslinks

import hashlib
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

SCHEMA_VERSION = "1"
LOCAL_STATE_DIR = ".skillhub"
IGNORED_FINGERPRINT_PARTS = {".git", ".skillhub", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:8]}"


def local_state_root(root: Path) -> Path:
    return root / LOCAL_STATE_DIR


def _entries(path):
    if os.name != "nt":
        yield from path.rglob("*")
        return
    for parent, dirs, files in os.walk(path, followlinks=False):
        for name in dirs + files:
            yield Path(parent) / name
        dirs[:] = [name for name in dirs if not fslinks.is_link(Path(parent) / name)]


def fingerprint_path(path: Path) -> str:
    digest = hashlib.sha256()
    path = path.expanduser()
    if not path.exists() and not fslinks.is_link(path):
        digest.update(b"missing"); digest.update(str(path).encode()); return digest.hexdigest()
    if fslinks.is_link(path):
        digest.update(b"symlink"); digest.update(str(fslinks.target(path)).encode()); return digest.hexdigest()
    if path.is_file():
        digest.update(b"file"); digest.update(path.name.encode())
        try: digest.update(path.read_bytes())
        except OSError as exc: digest.update(f"unreadable:{exc}".encode())
        return digest.hexdigest()
    digest.update(b"directory")
    for item in sorted(_entries(path), key=lambda value: str(value.relative_to(path))):
        relative = item.relative_to(path)
        if IGNORED_FINGERPRINT_PARTS.intersection(relative.parts): continue
        digest.update(str(relative).encode())
        if fslinks.is_link(item): digest.update(b"symlink"); digest.update(str(fslinks.target(item)).encode())
        elif item.is_file():
            digest.update(b"file")
            try: digest.update(item.read_bytes())
            except OSError as exc: digest.update(f"unreadable:{exc}".encode())
        elif item.is_dir(): digest.update(b"directory")
    return digest.hexdigest()


def payload_hash(payload: dict[str, Any], *, exclude: set[str] | None = None) -> str:
    excluded = exclude or set()
    raw = json.dumps({k: v for k, v in payload.items() if k not in excluded}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


@dataclass
class InstallAction:
    adapter: str; source: str; destination: str; action: str; reason: str; before: str = ""; after: str = ""


@dataclass
class InstallRecommendation:
    id: str; skill_path: str; project: str; recommended_scope: str; recommended_profile: str | None
    confidence: str; reasons: list[str]; why_not_global: list[str]; conflicts: list[dict[str, Any]]
    route_cost: dict[str, Any]; security_gate: str; limitations: list[str]
    schema_version: str = SCHEMA_VERSION; created_at: str = field(default_factory=now_iso)


@dataclass
class InstallPlan:
    id: str; scope: str; project: str; profile: str | None; actions: list[InstallAction]; conflicts: list[str]
    security_gate: str; source_fingerprints: dict[str, str]; target_fingerprints: dict[str, str]
    rollback_summary: str; verification_commands: list[str]; requires_global_approval: bool
    plan_hash: str = ""; approval: dict[str, Any] = field(default_factory=lambda: {"status": "not_requested"})
    schema_version: str = SCHEMA_VERSION; created_at: str = field(default_factory=now_iso)


@dataclass
class ChangeRecord:
    id: str; plan_id: str; plan_hash: str; project: str; scope: str; created: list[dict[str, str]]
    unchanged: list[dict[str, str]]; status: str; warnings: list[str]; verification: dict[str, Any]
    rolled_back_at: str | None = None; schema_version: str = SCHEMA_VERSION; created_at: str = field(default_factory=now_iso)
    assignment: dict[str, Any] | None = None


@dataclass
class VerificationRecord:
    id: str; change_record_id: str; status: str; checks: list[dict[str, Any]]; warnings: list[str]
    undo_available: bool; schema_version: str = SCHEMA_VERSION; created_at: str = field(default_factory=now_iso)


T = TypeVar("T")


def _validate_identifier(identifier: str) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", identifier, re.I):
        raise SystemExit(f"本机状态 id 格式无效:{identifier}")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        if temp.exists(): temp.unlink()


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file(): raise SystemExit(f"本机状态不存在: {path}")
    try: data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc: raise SystemExit(f"本机状态无法读取: {path}\n{exc}") from exc
    if not isinstance(data, dict) or str(data.get("schema_version")) != SCHEMA_VERSION:
        raise SystemExit(f"不支持的本机状态版本: {path}")
    return data


def _save(root: Path, folder: str, identifier: str, value: Any) -> Path:
    _validate_identifier(identifier)
    path = local_state_root(root) / folder / f"{identifier}.json"
    _atomic_write_json(path, asdict(value)); return path


def save_install_plan(root: Path, plan: InstallPlan) -> Path: return _save(root, "plans", plan.id, plan)


def load_install_plan(root: Path, plan_id: str) -> InstallPlan:
    _validate_identifier(plan_id)
    data = _load_json(local_state_root(root) / "plans" / f"{plan_id}.json")
    data["actions"] = [InstallAction(**item) for item in data.get("actions", [])]
    return InstallPlan(**data)


def save_change_record(root: Path, record: ChangeRecord) -> Path: return _save(root, "records", record.id, record)


def load_change_record(root: Path, record_id: str) -> ChangeRecord:
    _validate_identifier(record_id)
    return ChangeRecord(**_load_json(local_state_root(root) / "records" / f"{record_id}.json"))


def list_change_records(root: Path) -> list[ChangeRecord]:
    folder = local_state_root(root) / "records"
    if not folder.is_dir(): return []
    out: list[ChangeRecord] = []
    for path in sorted(folder.glob("*.json"), reverse=True):
        try: out.append(ChangeRecord(**_load_json(path)))
        except (SystemExit, TypeError): continue
    return out


def save_verification_record(root: Path, record: VerificationRecord) -> Path: return _save(root, "verifications", record.id, record)


def load_verification_record(root: Path, record_id: str) -> VerificationRecord:
    return VerificationRecord(**_load_json(local_state_root(root) / "verifications" / f"{record_id}.json"))
