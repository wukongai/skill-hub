"""Read actual Skill entry points without changing their registration or execution."""


from . import fslinks
from collections import deque
import errno
import stat
import hashlib
import json
import os
import re
from pathlib import Path

from .config import load_yaml
from . import agents, project_scan
from .inspector import read_observations
from .state import now_iso


def identity(path):
    return hashlib.sha256(str(path).encode()).hexdigest()


def lock_hints(base, scope):
    location = base / (
        ".agents/.skill-lock.json" if scope == "global" else "skills-lock.json"
    )
    try:
        if (
            fslinks.is_link(location)
            or not location.is_file()
            or location.stat().st_size > 2_000_000
        ):
            return {}
        data = json.loads(location.read_text(encoding="utf-8")).get("skills", {})
        return data if isinstance(data, dict) else {}
    except (OSError, AttributeError, ValueError, RecursionError):
        return {}


def annotate(root, state, items, home):
    registry = load_yaml(root / "registry.yaml").get("skills", {})
    created = {}
    for rec in state["records"]:
        if not rec.get("rolled_back_at"):
            for entry in rec["created"]:
                created.setdefault((entry["path"], entry["source"]), rec)
    hints = {}
    for item in items:
        meta = registry.get(item["key"], {})
        pkg = str(item.get("package") or "")
        repo, sep, folder = pkg.partition(" / ")
        item["origin"] = "local" if item["key"] else "unregistered"
        if (
            sep
            and re.fullmatch(r"[\w-]+/[\w.-]+", repo)
            and re.fullmatch(r"[a-f0-9]{64}", str(meta.get("archive_sha256", "")))
        ):
            item.update(origin="github", repository=repo, folder=folder)
        if meta.get("listing"):
            from .discovery import public_listing, CN

            link = public_listing(meta["listing"])
            if link:
                item["listing"] = link
                if (
                    link.startswith(CN)
                    and pkg == "skillhub.cn / " + link[len(CN) :]
                    and re.fullmatch(
                        r"[a-f0-9]{64}", str(meta.get("archive_sha256", ""))
                    )
                ):
                    item.update(
                        origin="tencent", repository="skillhub.cn/" + link[len(CN) :]
                    )
        if "plugins/cache/" in Path(item["source"]).as_posix():
            item["origin"] = "plugin"
        if not item["available"]:
            item["source_state"] = "unavailable"
        elif (Path(item["source"]) / "SKILL.md").is_symlink():
            item["source_state"] = "linked-file"
        else:
            item["source_state"] = "directory"
        item["manageable"] = (
            item["source_state"] == "directory" and item["origin"] != "plugin"
        )
        for entry in item["entries"]:
            if item["source_state"] == "linked-file":
                entry["linked_file"] = True
            base = Path(entry["project"]) if entry["project"] else home
            if base not in hints:
                hints[base] = lock_hints(base, entry["scope"])
            hint = hints[base].get(entry["name"])
            rec = created.get((entry["path"], item["source"]))
            if rec and entry["kind"] == "symlink" and entry["link"] == item["source"]:
                entry.update(
                    method="hub", record_id=rec["id"], installed=rec["created_at"]
                )
            elif isinstance(hint, dict) and (
                base / ".agents/skills" / entry["name"] == Path(entry["path"])
                or (
                    entry["scope"] == "project"
                    and entry["agent"] in ("codex", "claude-code")
                )
            ):
                entry["method"] = "skills-lock"
                if re.fullmatch(r"[\w-]+/[\w.-]+", str(hint.get("source", ""))):
                    entry["repository"] = hint["source"]
            elif item["origin"] == "plugin":
                entry["method"] = "plugin"
            else:
                entry["method"] = "unknown"


def link_dependencies(entry, known):
    """Follow the observed path, keeping relative symlink hops that resolve() hides."""
    path = Path(entry["path"])
    if path.resolve(strict=True) != Path(entry["target"]):
        raise ValueError("Link changed since the scan")
    if entry["kind"] != "symlink":
        if fslinks.is_link(path):
            raise ValueError("Directory changed since the scan")
        return set()
    if str(fslinks.target(path)) != entry["link"]:
        raise ValueError("Link changed since the scan")
    pending = deque(Path(entry["link"]).parts)
    current = path.parent
    found = set()
    remaining = 48
    while pending:
        part = pending.popleft()
        if part == "..":
            current = current.parent
            continue
        step = current / part
        info = step.lstat()
        if stat.S_ISLNK(info.st_mode) or fslinks.junction_info(info):
            remaining -= 1
            if remaining < 0:
                raise ValueError("Unable to verify the complete link chain")
            # Identity also handles spelling differences on case-insensitive volumes.
            key = (info.st_dev, info.st_ino)
            if key in known:
                found.add(known[key])
            pending.extendleft(reversed(fslinks.target(step).parts))
        else:
            current = step
    if not current.samefile(entry["target"]):
        raise ValueError("Source changed during review")
    return found


def review_overlap(item, assignments, profiles):
    """Annotate the current read-only snapshot. Only direct Agent matches qualify."""
    entries = item["entries"]
    groups = {}
    for i, e in enumerate(entries):
        e.pop("overlap", None)
        # Shared readers are only hints. An alias can serve a different purpose.
        group = groups.setdefault(
            (e["agent"], e["name"]), {"global": [], "project": []}
        )
        group[e["scope"]].append(i)
    overlaps = [g for g in groups.values() if g["global"] and g["project"]]
    if not overlaps:
        return
    dependents = [[] for _ in entries]
    complete = True
    try:
        known = {}
        for i, e in enumerate(entries):
            if e["kind"] == "symlink":
                info = Path(e["path"]).lstat()
                known[(info.st_dev, info.st_ino)] = i
        for i, e in enumerate(entries):
            for j in link_dependencies(e, known):
                dependents[j].append(i)
    except (OSError, RuntimeError, ValueError):
        complete = False
    for g in overlaps:
        for i in g["global"] + g["project"]:
            e = entries[i]
            bundles = []
            for name in assignments.get(e["project"], []):
                p = profiles.get(name)
                if (
                    p
                    and e["agent"] in p["adapters"]
                    and set(item["keys"]).intersection(p["skills"])
                ):
                    bundles.append(name)
            if e["kind"] == "directory":
                reason = "original"
            elif dependents[i]:
                reason = "dependency"
            elif not complete or not item["manageable"]:
                reason = "unverified"
            elif bundles:
                reason = "bundle"
            elif e["method"] != "unknown":
                reason = "managed"
            else:
                reason = "check"
            e["overlap"] = dict(
                other=g["project" if e["scope"] == "global" else "global"],
                reason=reason,
                dependents=dependents[i],
                profiles=bundles,
            )


def local_alert_target(target, home, base):
    return target not in (home, base) and (
        target.is_relative_to(home) or target.is_relative_to(base)
    )


def missing_main(target, home, base):
    """Check a bounded set of immediate children, without reading their contents."""
    if not local_alert_target(target, home, base):
        return {"missing": "unknown"}
    try:
        if (target / "SKILL.md").exists():
            return {"missing": "type"}
        result = "empty"
        with os.scandir(target) as entries:
            for index, child in enumerate(entries):
                result = "contents"
                if index >= 64:
                    break
                if child.name.startswith(".") or not child.is_dir(follow_symlinks=False):
                    continue
                marker = Path(child.path) / "SKILL.md"
                if not fslinks.is_link(marker) and marker.is_file():
                    return {"missing": "nested", "child": child.name}
        return {"missing": result}
    except OSError:
        return {"missing": "unknown"}


def read_catalog(root, state, project, practice):
    home = root.parent if practice else Path.home().resolve()
    rows = {}
    issues = []
    observation_warnings = []
    receipts = read_observations(root, observation_warnings)
    by_name = {}
    coverage = []
    roots = {home: "global"}
    if practice:
        roots[root.parent / "练习项目"] = "project"
    else:
        paths = [p["path"] for p in state["projects"]]
        if project:
            paths.append(str(project))
        for value in paths:
            p = Path(value)
            if p.is_absolute() and p not in {home, Path(p.anchor)}:
                roots[p] = "project"
    project_dirs = agents.scan_dirs(root, "project", practice)
    targets = {
        name: str(agents.PROJECT[name])
        for name in agents.supported("project", practice)
    }
    detection = project_scan.discover(
        home, [path for _, path in project_dirs], practice
    )
    for path in detection["projects"]:
        roots.setdefault(Path(path), "project")
    global_dirs = agents.scan_dirs(root, "global", practice)

    def row(source):
        path = str(source)
        if path not in rows:
            rows[path] = dict(
                id=identity(path),
                name=source.name,
                source=path,
                key=None,
                keys=[],
                package=None,
                entries=[],
                available=(source / "SKILL.md").is_file(),
            )
        return rows[path]

    for skill in state["library"]:
        p = Path(skill["source"]).expanduser()
        try:
            p = p.resolve()
        except (OSError, RuntimeError):
            pass
        item = row(p)
        if not item["key"]:
            item.update(
                key=skill["key"], name=skill["name"], package=skill.get("package")
            )
        item["keys"].append(skill["key"])
    for base, scope in roots.items():
        folders = global_dirs if scope == "global" else project_dirs
        for agent, relative in folders:
            folder = base / relative
            status = dict(
                scope=scope,
                agent=agent,
                project=str(base) if scope == "project" else "",
                folder=str(folder),
                status="ok",
            )
            coverage.append(status)
            try:
                if (
                    not base.is_dir()
                    or not folder.is_relative_to(base)
                    or not Path(relative).parts
                    or ".." in Path(relative).parts
                ):
                    status.update(status="unavailable", reason="base")
                    continue
                if base.resolve() != base or folder.resolve() != folder:
                    status.update(status="unavailable", reason="redirected")
                    continue
                children = list(agents.children(folder, agent))
            except FileNotFoundError:
                status["status"] = "absent"
                continue
            except (OSError, RuntimeError) as exc:
                reason = "unreadable"
                if isinstance(exc, PermissionError):
                    reason = "permission"
                elif isinstance(exc, NotADirectoryError):
                    reason = "not_directory"
                elif isinstance(exc, RuntimeError) or exc.errno == errno.ELOOP:
                    reason = "loop"
                status.update(status="unavailable", reason=reason)
                continue
            for path in children:
                if path.name.startswith("."):
                    continue
                entry = dict(
                    agent=agent,
                    shared=[] if practice else agents.shared_readers(relative, scope),
                    scope=scope,
                    project=status["project"],
                    path=str(path),
                    name=path.name,
                )
                try:
                    info = path.lstat()
                    link = stat.S_ISLNK(info.st_mode) or fslinks.junction_info(info)
                    if fslinks.junction_info(info):
                        entry["junction"] = True
                    try:
                        target = path.resolve(strict=True)
                    except (OSError, RuntimeError) as exc:
                        # A permission error does not prove the destination is gone.
                        missing = (
                            isinstance(
                                exc,
                                (FileNotFoundError, NotADirectoryError, RuntimeError),
                            )
                            or exc.errno == errno.ELOOP
                        )
                        issues.append(
                            dict(
                                entry,
                                status="broken" if link and missing else "unreadable",
                                link=str(fslinks.target(path)) if link and missing else "",
                            )
                        )
                        continue
                    if practice and not target.is_relative_to(home):
                        issues.append(dict(entry, status="outside"))
                        continue
                    if not stat.S_ISDIR(target.stat().st_mode):
                        issues.append(dict(entry, status="not_directory"))
                        continue
                    main = target / "SKILL.md"
                    try:
                        is_main = stat.S_ISREG(main.stat().st_mode)
                    except OSError as exc:
                        if (
                            not isinstance(exc, (FileNotFoundError, NotADirectoryError))
                            and exc.errno != errno.ELOOP
                        ):
                            raise
                        if fslinks.is_link(main):
                            issues.append(
                                dict(
                                    entry,
                                    path=str(path / "SKILL.md"),
                                    status="broken",
                                    link=str(fslinks.target(main)),
                                    main_link=True,
                                    container=str(target),
                                )
                            )
                            continue
                        is_main = False
                    if not is_main:
                        issues.append(
                            dict(
                                entry,
                                status="invalid",
                                target=str(target),
                                link=str(fslinks.target(path)) if link else "",
                                **missing_main(target, home, base),
                            )
                        )
                        continue
                    entry.update(
                        kind="symlink" if link else "directory",
                        target=str(target),
                        link=str(fslinks.target(path)) if link else "",
                    )
                    # A relative link need not be a chain. Check its immediate hop.
                    entry["via_link"] = (
                        link and fslinks.is_link(path.parent / entry["link"])
                    )
                    entry["evidence"] = receipts.get((agent, str(path), str(target)))
                    row(target)["entries"].append(entry)
                    by_name.setdefault(path.name.casefold(), set()).add(str(target))
                except (OSError, RuntimeError):
                    issues.append(dict(entry, status="unreadable"))
    items = sorted(
        rows.values(),
        key=lambda x: (
            not x["available"],
            not bool(x["entries"]),
            not bool(x["key"]),
            x["name"].casefold(),
            x["source"],
        ),
    )
    annotate(root, state, items, home)
    from .versions import enrich

    assignments = {p["path"]: p["profiles"] for p in state["projects"]}
    profiles = {p["name"]: p for p in state.get("profiles", [])}
    for item in items:
        review_overlap(item, assignments, profiles)
        enrich(root, item)
        groups = {}
        seen = set()
        for position, entry in enumerate(item["entries"]):
            if entry["kind"] != "symlink" or entry["path"] in seen:
                continue
            seen.add(entry["path"])
            group = (entry["project"], entry["agent"])
            groups.setdefault(group, []).append(position)
        item["link_groups"] = [
            dict(project=project, agent=agent, positions=positions)
            for (project, agent), positions in groups.items()
        ]
    return dict(
        items=items,
        issues=issues,
        coverage=coverage,
        targets=targets,
        agent_names={
            name: agents.NAMES[name] for name in agents.supported("project", True)
        }
        if practice
        else agents.NAMES,
        manual_agents={} if practice else agents.MANUAL,
        discovery=detection,
        home=str(home),
        checked_at=now_iso(),
        observation_warnings=observation_warnings,
        collisions=[
            dict(name=name, sources=sorted(sources))
            for name, sources in sorted(by_name.items())
            if len(sources) > 1
        ],
    )
