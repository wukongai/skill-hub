"""Read only conventional project directories. Never follow symlink parents."""


from . import fslinks
import os
from pathlib import Path
from itertools import islice

# Depth below a parent, not a recursive disk search.
PARENTS = {
    "Documents/CodingProject": 2,
    "Documents": 1,
    "Projects": 2,
    "Developer": 2,
    "Code": 2,
    "CodingProject": 2,
    "Documents/Projects": 2,
    ".codex/worktrees": 2,
}
SKIP = {
    "node_modules",
    "target",
    "__pycache__",
    "venv",
    "build",
    "vendor",
    "dist",
    "out",
    "Pods",
    "cache",
    "coverage",
    "Library",
    "DerivedData",
}
MAX_CHILDREN = 400
MAX_DIRS = 3200
MAX_PROJECTS = 180


def discover(home, relatives, practice):
    result = {"projects": {}, "parents": [], "skipped": [], "limited": False}
    if practice:
        return result
    remaining = MAX_DIRS
    seen = set()
    # Probe the top-level agent directories once, before checking deeper paths.
    probes = {
        Path(rel).parts[0]
        for rel in relatives
        if rel
        and Path(rel).parts
        and not Path(rel).is_absolute()
        and ".." not in Path(rel).parts
    }

    def check(parent, levels, kind):
        nonlocal remaining
        if remaining <= 0 or len(result["projects"]) >= MAX_PROJECTS:
            result["limited"] = True
            return
        try:
            with os.scandir(parent) as it:
                entries = list(
                    islice(
                        (
                            e
                            for e in it
                            if not e.name.startswith(".")
                            and e.name not in SKIP
                            and e.is_dir(follow_symlinks=False)
                            and not fslinks.junction(Path(e.path))
                        ),
                        MAX_CHILDREN + 1,
                    )
                )
        except OSError:
            result["skipped"].append(str(parent))
            return
        if len(entries) > MAX_CHILDREN:
            result["limited"] = True
        follow = []
        for entry in sorted(entries[:MAX_CHILDREN], key=lambda e: e.name.casefold()):
            if remaining <= 0 or len(result["projects"]) >= MAX_PROJECTS:
                result["limited"] = True
                break
            current = Path(entry.path)
            if levels > 1:
                follow.append(current)
            if current in seen:
                continue
            seen.add(current)
            remaining -= 1
            try:
                if not any(
                    (current / d).is_dir() and not fslinks.is_link(current / d)
                    for d in probes
                ):
                    continue
                for rel in relatives:
                    folder = current / rel
                    if (
                        not folder.is_relative_to(current)
                        or ".." in folder.parts
                        or not folder.is_dir()
                        or folder.resolve() != folder
                    ):
                        continue
                    with os.scandir(folder) as skills:
                        if any(
                            not s.name.startswith(".")
                            and (fslinks.is_link(Path(s.path)) or s.is_dir(follow_symlinks=False))
                            for s in skills
                        ):
                            result["projects"][str(current)] = kind
                            break
            except (OSError, RuntimeError):
                result["skipped"].append(str(current))
        for child in follow:
            if remaining <= 0:
                result["limited"] = True
                break
            check(child, levels - 1, kind)

    for name, depth in PARENTS.items():
        parent = home / name
        try:
            if not parent.is_dir() or parent.resolve() != parent:
                continue
        except (OSError, RuntimeError):
            result["skipped"].append(str(parent))
            continue
        result["parents"].append({"path": str(parent), "depth": depth})
        check(parent, depth, "worktree" if name == ".codex/worktrees" else "discovered")
    return result
