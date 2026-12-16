"""Choose configuration independently of the Python installation directory."""

from __future__ import annotations

from . import fslinks

import os
from pathlib import Path

DEFAULTS = Path(__file__).resolve().parent / "defaults"
SEEDS = ("registry.yaml", "adapters/claude-code.yaml", "adapters/codex.yaml")
READ_ONLY = {"inspect", "open", "report", "inventory", "list"}


def config_root(explicit: Path | None, command: str) -> Path:
    if explicit is not None:
        return explicit.expanduser().resolve()
    override = os.environ.get("SKILLHUB_HOME")
    if override:
        return Path(override).expanduser().resolve()
    # Respect the original private editable checkout, never an arbitrary cwd.
    checkout = Path(__file__).resolve().parents[2]
    if (
        command != "init"
        and (checkout / "src/skillhub/bootstrap.py").resolve()
        == Path(__file__).resolve()
        and (checkout / "registry.yaml").is_file()
    ):
        return checkout
    personal = Path.home() / ".skillhub"
    if (
        command in READ_ONLY
        and not (personal / "registry.yaml").exists()
        and not (personal / "adapters").exists()
    ):
        return DEFAULTS
    return personal


def initialize(root: Path) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    created = []
    for folder in ("adapters", "profiles"):
        directory = root / folder
        if fslinks.is_link(directory):
            raise ValueError(f"配置目录是链接，请先核对 {directory}")
        directory.mkdir(exist_ok=True)
    for name in SEEDS:
        data = (DEFAULTS / name).read_bytes()
        dest = root / name
        try:
            with dest.open("xb") as out:
                out.write(data)
        except FileExistsError:
            if fslinks.is_link(dest) or not dest.is_file():
                raise ValueError(f"请检查已有配置路径 {dest}") from None
        else:
            created.append(dest)
    return created
