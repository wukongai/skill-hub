"""Same-origin manager. The independent inspector never mounts this handler."""


from . import fslinks
import json
import os
import stat
import subprocess
import sys
import threading
import zipfile
from dataclasses import asdict
from pathlib import Path

from . import __version__, github, library, serve, personal, agents as hosts
from .config import load_registry, load_state
from .inspector import inspect_skills
from .inspector_http import handler_for
from .install_planner import undo_change_record, verify_change_record
from .state import list_change_records, load_change_record, load_install_plan, now_iso

PLATFORM = sys.platform
WEB = Path(__file__).parent / "web"


def snapshot(root, project, practice):
    result = serve.build_state(root, with_inventory=False)
    library.bundle_meta(root, result["profiles"], result["projects"])
    result.update(
        version=__version__,
        local_audit=bool(os.environ.get("SKILLHUB_ENGINEERING_CLI")) and not practice,
        folder_picker=PLATFORM in ("darwin", "win32") and not practice,
        windows=PLATFORM == "win32",
        finder=PLATFORM == "darwin",
        practice=practice,
        suggested=str(project or ""),
        library=[
            {
                "key": s.key,
                "name": s.display_name,
                "source": str(s.source),
                "package": s.package,
                "available": (s.source / "SKILL.md").is_file(),
            }
            for s in load_registry(root).values()
        ],
    )
    result["examples"] = (
        [str(root.parent / "示例来源" / key) for key in ("meeting-notes", "copy-check")]
        if practice
        else []
    )
    result["records"] = []
    for record in list_change_records(root):
        if record.scope not in ("profile", "project", "global"):
            continue
        # The assignment is cumulative. Read the individual operation from its plan.
        name = None
        try:
            plan = load_install_plan(root, record.plan_id)
            if plan.project == record.project and plan.plan_hash == record.plan_hash:
                name = plan.profile
        except (SystemExit, KeyError, TypeError, ValueError, OSError):
            pass  # Preserve the historical entry even if its plan is unavailable.
        result["records"].append(dict(asdict(record), profile=name))
    from .locations import read_catalog

    result["catalog"] = read_catalog(root, result, project, practice)
    active = []
    result["inactive_projects"] = []
    for p in result["projects"]:
        if p["path"] == result["catalog"]["home"]:
            continue
        try:
            library.project_path(root, p["path"], practice)
        except (OSError, ValueError, RuntimeError):
            try:
                mode = Path(p["path"]).stat().st_mode
                reason = "invalid" if stat.S_ISDIR(mode) else "not_directory"
            except FileNotFoundError:
                reason = "missing"
            except (OSError, RuntimeError):
                reason = "unreadable"
            result["inactive_projects"].append(dict(p, reason=reason))
            continue
        p["installed"] = sum(
            1
            for row in result["catalog"]["items"]
            for entry in row["entries"]
            if entry["project"] == p["path"]
        )
        active.append(p)
    result["projects"] = active
    choices = {p["path"] for p in active}
    for path in result["catalog"]["discovery"]["projects"]:
        try:
            if str(library.project_path(root, path, practice)) == path:
                choices.add(path)
        except (OSError, ValueError, RuntimeError):
            continue
    result["project_choices"] = sorted(choices)
    # A detected working folder can be inspected even when it cannot be saved.
    result["can_add_startup"] = False
    if project and not any(p["path"] == str(project) for p in active):
        try:
            result["can_add_startup"] = str(
                library.project_path(root, project, practice)
            ) == str(project)
        except (OSError, ValueError, RuntimeError):
            pass
    result["alert_folders"] = alert_folders(result)
    if not practice:
        personal.attach(root, result)
    return result


def direct_base(root, scope, value, practice):
    if scope == "global":
        home = Path.home().resolve()
        if practice or value not in (None, "", str(home)):
            raise ValueError("全局仅限个人模式下当前用户的主目录。")
        return home
    if scope != "project":
        raise ValueError("请选择项目或全局范围。")
    base = library.project_path(root, value, practice)
    if str(base) not in load_state(root)["projects"]:
        raise ValueError("请先在“我的技能 → 已安装 → 项目安装”添加目标项目目录。")
    return base


def check_destination(root, base, agent, source, display):
    scope = "global" if base == Path.home().resolve() else "project"
    rel = hosts.install_dir(root, agent, scope)
    if (
        rel.is_absolute()
        or ".." in rel.parts
        or not rel.parts
        or (base / rel).resolve() != base / rel
    ):
        raise ValueError("目标文件夹改变或含链接，已停止。")
    dest = base / rel / display
    if (
        dest.parent != base / rel
        or display in ("", ".", "..")
        or dest.parent.is_relative_to(source)
    ):
        raise ValueError("入口位置无效，不能在来源内创建链接。")
    return dest


def single_destination(root, base, agent, source, display, *, checking=False):
    """Reuse an existing same-name installation in this Agent's other scan directory."""
    dest = check_destination(root, base, agent, source, display)
    if fslinks.is_link(dest) or dest.exists():
        return dest
    scope = "global" if base == Path.home().resolve() else "project"
    for owner, relative in hosts.EXTRA_READS[scope]:
        if owner != agent:
            continue
        existing = base / relative / display
        if existing == dest or not existing.exists():
            continue
        try:
            if existing.parent.resolve() != existing.parent or existing.resolve(strict=True) != source:
                continue
        except (FileNotFoundError, NotADirectoryError):
            continue
        if checking:
            return existing
        # Never redirect a write into a scan-only directory.
        raise ValueError("该 Agent 在此范围已使用同一真源，请刷新后查看已有路径。")
    return dest


def single(root, route, data, practice):
    from .install_planner import apply_install_plan, create_install_plan

    if route == "single-plan":
        base = direct_base(root, data.get("scope"), data.get("project"), practice)
        agents = data.get("agents")
        key = data.get("key")
        skill = load_registry(root).get(key)
        if (
            not skill
            or not isinstance(agents, list)
            or not agents
            or not all(isinstance(a, str) for a in agents)
            or len(set(agents)) != len(agents)
        ):
            raise ValueError("请选择已登记的 Skill 和目标 Agent。")
        source = skill.source.resolve(strict=True)
        if "plugins/cache/" in source.as_posix() or (source / "SKILL.md").is_symlink():
            raise ValueError("插件缓存或链接声明不可直接分发。")
        if practice and not source.is_relative_to(root.parent):
            raise ValueError("仅允许练习来源。")
        if practice and not set(agents).issubset(hosts.PRACTICE):
            raise ValueError("独立练习仅允许教学 Agent。")
        for agent in agents:
            single_destination(root, base, agent, source, skill.display_name)
        plan = create_install_plan(
            root,
            source,
            base,
            scope=data["scope"],
            direct_key=key,
            adapter_names=agents,
        )
        return {"plan": asdict(plan)}
    plan = load_install_plan(root, library.identifier(data.get("plan_id")))
    if (
        data.get("confirmed") is not True
        or plan.id != data.get("plan_id")
        or not plan.actions
        or plan.profile
        or plan.approval.get("status") != "not_requested"
        or "direct_key" not in plan.approval
    ):
        raise ValueError("计划无效、已执行或未确认，请重新预览。")
    base = direct_base(root, plan.scope, plan.project, practice)
    skill = load_registry(root).get(plan.approval["direct_key"])
    if not skill or str(base) != plan.project:
        raise ValueError("来源或目标发生变化。")
    for action in plan.actions:
        if practice and action.adapter not in hosts.PRACTICE:
            raise ValueError("仅允许练习目标。")
        src = skill.source.resolve(strict=True)
        dest = single_destination(root, base, action.adapter, src, skill.display_name)
        if str(src) != action.source or str(dest) != action.destination:
            raise ValueError("预览已过期。")
    global_scope = plan.scope == "global"
    if global_scope != plan.requires_global_approval or (
        global_scope and data.get("confirm_global") is not True
    ):
        raise ValueError("请再次确认该全局变更会影响当前用户的多个项目。")
    record = apply_install_plan(
        root,
        plan.id,
        approved=True,
        global_approved=global_scope,
        approval_source="workbench_single",
    )
    if record.status != "verified":
        raise ValueError("安装后验证失败，请查看操作记录。")
    return {"record": asdict(record)}


def read_skill(item, limit):
    """Read the scanned original's plain text without following an internal link."""
    folder = Path(item["source"])
    if not folder.is_absolute() or folder.resolve(strict=True) != folder:
        raise ValueError("原目录已变化，请刷新技能库。")
    marker = folder / "SKILL.md"
    if fslinks.is_link(marker) or not marker.is_file():
        raise ValueError("请在原目录中核对 SKILL.md 文件。")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(marker, flags), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("只支持阅读普通文件。")
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("SKILL.md 超过 512 KB，请打开原目录查看。")
    return {"markdown": raw.decode("utf-8", errors="replace")}


def open_source_folder(item):
    folder = Path(item["source"])
    marker = folder / "SKILL.md"
    if (
        not folder.is_absolute()
        or not folder.is_dir()
        or folder.resolve(strict=True) != folder
        or not marker.is_file()
        or fslinks.is_link(marker)
    ):
        raise ValueError("原文件目录已变化，请刷新技能库。")
    return open_directory(folder)


def open_review_folder(item, data):
    """Open the scanned parent, never the link or its target."""
    if set(data) != {"item", "path", "link"} or not item["manageable"]:
        raise ValueError("请从当前的项目安装重叠列表选择路径。")
    for entry in item["entries"]:
        if (
            entry["path"] != data["path"]
            or entry["scope"] != "project"
            or entry["kind"] != "symlink"
            or entry["link"] != data["link"]
            or entry.get("overlap", {}).get("reason") != "check"
        ):
            continue
        path = Path(entry["path"])
        if (
            fslinks.is_link(path)
            and path.parent.resolve(strict=True) == path.parent
            and path.parent.is_relative_to(Path(entry["project"]))
            and str(fslinks.target(path)) == entry["link"]
            and str(path.resolve(strict=True)) == item["source"]
        ):
            return open_directory(path.parent)
    raise ValueError("项目链接或依赖已变化，请刷新后重新检查。")


def alert_folders(state):
    """Bind each live alert to one directory. Never launch a file or broken link."""
    from .locations import identity, local_alert_target

    if state["practice"]:
        return {}
    catalog = state["catalog"]
    home = Path(catalog["home"])
    options = {}

    def offer(path, code, mode="parent", target=None, link=""):
        folder = target if target else path.parent
        try:
            if (
                not folder.is_absolute()
                or folder == Path(folder.anchor)
                or folder.resolve(strict=True) != folder
                or not folder.is_dir()
            ):
                return
            info = folder.stat()
            signature = [
                str(path),
                code,
                mode,
                str(folder),
                info.st_dev,
                info.st_ino,
                link,
            ]
            try:
                entry = path.lstat()
                signature.extend([entry.st_dev, entry.st_ino])
            except OSError:
                if mode != "parent":
                    return
            options[str(path)] = dict(
                id=identity(json.dumps(signature)), mode=mode, folder=str(folder)
            )
        except (OSError, RuntimeError):
            return

    for item in catalog["items"]:
        if item["key"] and not item["available"]:
            source = Path(item["source"])
            if source != home and source.is_dir() and not fslinks.is_link(source):
                offer(source, "source", "directory", source)
            else:
                offer(source, "source")
    inactive = {project["path"] for project in state["inactive_projects"]}
    for project in inactive:
        offer(Path(project), "project")
    for row in catalog["coverage"]:
        if row["status"] == "unavailable" and row["project"] not in inactive:
            offer(Path(row["folder"]), "folder")
    for issue in catalog["issues"]:
        code = issue["status"]
        path = Path(issue["path"])
        base = Path(issue["project"]) if issue["project"] else home
        if issue.get("main_link"):
            parent = Path(issue["container"])
            if local_alert_target(parent, home, base):
                offer(path, code, "parent", parent, issue["link"])
            continue
        if code == "invalid":
            target = Path(issue["target"])
            if target == path:
                offer(path, code, "directory", target)
                continue
            if local_alert_target(target, home, base):
                offer(path, code, "target", target, issue.get("link"))
                continue
        if code in {"invalid", "broken", "not_directory", "unreadable"}:
            offer(path, code, link=issue.get("link"))
    return options


def open_alert_folder(root, project, practice, data):
    if practice or set(data) != {"id"} or not isinstance(data["id"], str):
        raise ValueError("只能从本机安装检查中打开目录。")
    options = snapshot(root, project, False)["alert_folders"]
    for path, option in options.items():
        if data["id"] != option["id"]:
            continue
        folder = Path(option["folder"])
        location = Path(path).parent if option["mode"] == "parent" else Path(path)
        try:
            if (
                folder.is_dir()
                and folder.resolve(strict=True) == folder
                and location.resolve(strict=True) == folder
            ):
                return open_directory(folder)
        except (OSError, RuntimeError):
            pass
        break
    raise ValueError("告警或目录已变化，请点“重新检查”后再打开。")


def open_directory(folder):
    if PLATFORM == "win32":
        try:
            os.startfile(str(folder), "open")
        except OSError as exc:
            raise ValueError("无法打开目录，请在资源管理器中检查路径。") from exc
        return {"opened": True}
    if PLATFORM == "darwin":
        command = ["/usr/bin/open", "-a", "Finder", str(folder)]
    elif PLATFORM.startswith("linux") and Path("/usr/bin/xdg-open").is_file():
        command = ["/usr/bin/xdg-open", str(folder)]
    else:
        raise ValueError("请在本机文件管理器中按所示路径打开目录。")
    try:
        subprocess.run(
            command,
            check=True,
            timeout=10,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("未能打开目录。请在本机文件管理器中核对路径。") from exc
    return {"opened": True}


def pick_project(root, practice, data):
    if not practice and not data and PLATFORM == "win32":
        ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        try:
            result = subprocess.run(
                [str(ps), "-NoProfile", "-STA", "-Command",
                 "Add-Type -AssemblyName System.Windows.Forms; "
                 "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
                 "$d=New-Object Windows.Forms.FolderBrowserDialog; "
                 "if ($d.ShowDialog() -eq 'OK') { [Console]::Write($d.SelectedPath) }"],
                capture_output=True, timeout=120, check=True,
            )
            selected = result.stdout.decode("utf-8")
        except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
            raise ValueError("未能选择目录，请直接粘贴项目路径。") from exc
        return {"project": str(library.project_path(root, selected)) if selected else None}
    if practice or data or PLATFORM != "darwin":
        raise ValueError("当前模式无法选择文件夹。")
    script = (
        "try\n"
        'return POSIX path of (choose folder with prompt "选择你用 Agent 打开的项目根目录")\n'
        "on error number -128\n"
        'return ""\n'
        "end try"
    )
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("未能选择文件夹，可直接粘贴项目路径。") from exc
    selected = result.stdout.rstrip("\r\n")
    return {"project": str(library.project_path(root, selected)) if selected else None}


def target_status(root, data, practice):
    """Check the final, canonical destinations without registering or planning."""
    scope = data.get("scope")
    if scope == "project":
        base = library.project_path(root, data.get("project"), practice)
    else:
        base = direct_base(root, scope, data.get("project"), practice)
    skill = load_registry(root).get(data.get("key"))
    if not skill:
        raise ValueError("请重新选择已经登记的 Skill。")
    source = skill.source.resolve(strict=True)
    marker = source / "SKILL.md"
    if (
        not marker.is_file()
        or fslinks.is_link(marker)
        or "plugins/cache/" in source.as_posix()
        or (practice and not source.is_relative_to(root.parent))
    ):
        raise ValueError("原文件已更改或不支持分发，请刷新。")
    from .install_planner import _action_for

    targets = {}
    for name in hosts.supported(scope, practice):
        if (
            name in hosts.PRACTICE
            and not (root / "adapters" / (name + ".yaml")).is_file()
        ):
            continue
        try:
            dest = single_destination(
                root, base, name, source, skill.display_name, checking=True
            )
            action = _action_for(name, source, dest)
            status = action.action
            if status == "keep":
                status = "original" if dest == source else "linked"
            targets[name] = dict(status=status, path=str(dest))
        except (OSError, ValueError, RuntimeError):
            targets[name] = dict(status="unavailable", path="")
    return {
        "base": str(base),
        "source": str(source),
        "associated": scope == "global" or str(base) in load_state(root)["projects"],
        "targets": targets,
    }


def security_summary(item, report):
    """Retain only the last static verdict while this server is running."""
    valid = (
        report.get("status") == "checked"
        and report.get("source") == item["source"]
        and report.get("security") in {"blocked", "review", "clear"}
        and type(report.get("scanned")) is int
        and report["scanned"] > 0
    )
    return dict(
        version=item["version"]["digest"],
        time=now_iso(),
        status=report["security"] if valid else "failed",
        partial=bool(valid and report.get("partial")),
        scanned=report["scanned"] if valid else 0,
    )


def security_group(state, data):
    from . import study, study_audit

    ids = data.get("items")
    if (
        not state["local_audit"]
        or state["practice"]
        or set(data) != {"items"}
        or not isinstance(ids, list)
        or not 1 <= len(ids) <= 4
        or not all(isinstance(k, str) for k in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("请在已配置体检工具的个人工作台选择 1 到 4 份原件。")
    items = {
        item["id"]: item for item in state["catalog"]["items"] if item["available"]
    }
    if any(key not in items for key in ids):
        raise ValueError("体检范围已变化，请刷新后重试。")
    results = {}
    for key in ids:
        item = items[key]
        source = Path(item["source"])
        try:
            expected = study_audit.digest(study.read(source, "SKILL.md"))
            report = study_audit.inspect(source, expected)
        except (OSError, ValueError, RuntimeError):
            report = {}
        results[key] = security_summary(item, report)
    return results


def manage(root, route, data, practice, *, startup_project=None):
    if practice and (
        route.startswith("market-") or route in {"github-preview", "github-import"}
    ):
        raise ValueError("独立练习只使用本机示例，请回到个人模式查找公开 Skill。")
    if route.startswith("market-"):
        from .discovery import handle

        return handle(root, route[7:], data)
    if route == "usage-refresh":
        from .usage import configure

        if practice:
            raise ValueError("独立练习不接入个人统计。")
        return configure(
            root, snapshot(root, startup_project, False)["catalog"]["items"], data
        )
    if route == "personal-save":
        if practice:
            raise ValueError("练习区不写入个人数据。")
        items = snapshot(root, startup_project, False)["catalog"]["items"]
        return personal.save(root, items, data)
    if route == "target-status":
        return target_status(root, data, practice)
    if route == "open-alert-folder":
        return open_alert_folder(root, startup_project, practice, data)
    if route == "pick-project":
        return pick_project(root, practice, data)
    if route in ("single-plan", "single-apply"):
        return single(root, route, data, practice)

    def project(value):
        return library.project_path(root, value, practice)

    if route in {
        "remember",
        "version-history",
        "upstream",
        "adopt",
        "open-folder",
        "open-link-folder",
        "read-skill",
        "read-skill-file",
        "study-case",
        "study-audit",
    }:
        from . import versions

        entries = snapshot(root, startup_project, practice)["catalog"]["items"]
        item = next((i for i in entries if i["id"] == data.get("item")), None)
        if not item or not item["available"]:
            raise ValueError("未找到可读取的来源，请在“项目安装”添加项目目录后刷新。")
        if route == "open-link-folder":
            if practice:
                raise ValueError("练习模式不打开实际安装目录。")
            return open_review_folder(item, data)
        if route in {
            "open-folder",
            "read-skill",
            "read-skill-file",
            "study-case",
            "study-audit",
        }:
            from . import study

            source = Path(item["source"])
            if practice and not source.resolve().is_relative_to(root.parent.resolve()):
                raise ValueError("仅允许查看练习目录中的原件。")
            if route == "study-audit":
                from . import study_audit

                if practice or set(data) != {"item", "digest"}:
                    raise ValueError("请从所选 Skill 的详解中发起本机体检。")
                report = study_audit.inspect(source, data["digest"])
                if report.get("status") in {"checked", "unavailable"}:
                    report["security_checks"] = {
                        item["id"]: security_summary(item, report)
                    }
                return report
            if route == "read-skill-file" and set(data) == {"item", "path"}:
                return {"text": study.read(source, data["path"])}
            if route == "read-skill" and set(data) == {"item", "folder"} and data["folder"] is True:
                return study.browse(source)
            if set(data) != {"item"} or route == "read-skill-file":
                raise ValueError("仅允许打开本次检测到的原文件目录。")
            if route == "read-skill":
                return read_skill(item, versions.LIMIT)
            if route == "study-case":
                from .case_study import explain

                return explain(source, practice=practice)
            return open_source_folder(item)
        if route == "remember":
            return versions.remember(root, item, data.get("digest"))
        if route == "version-history":
            return {"history": versions.git_history(item["source"])}
        if route == "upstream":
            return {"remote": versions.upstream(item)}
        if practice or item["key"] or not item["manageable"]:
            raise ValueError("此来源不能直接登记。")
        return {"item": library.register(root, item["source"], data.get("key"))}
    if route == "project-scan":
        target = project(data.get("project"))
        if str(target) not in load_state(root)["projects"]:
            raise ValueError("请先添加该项目目录。")
        return inspect_skills(
            root,
            target,
            scopes=["project"],
            home=root.parent if practice else None,
            workbench=not practice,
        )
    if route == "local":
        source = library.directory(data.get("source"))
        if practice and not source.is_relative_to(root.parent / "示例来源"):
            raise ValueError("练习模式仅允许登记示例来源。")
        return {"item": library.register(root, source, data.get("key"))}
    if route == "github-preview":
        return github.preview(data.get("repo"))
    if route == "github-import":
        return {
            "item": github.import_skill(
                root,
                data.get("repo"),
                data.get("folder"),
                data.get("digest"),
                data.get("key"),
            )
        }
    if route == "profile-add":
        return library.add_members(root, data, practice)
    if route == "profile":
        if practice and (
            not isinstance(data.get("agents"), list)
            or any(a not in hosts.PRACTICE for a in data["agents"])
        ):
            raise ValueError("练习仅允许教学 Agent。")
        return {
            "name": library.create_profile(
                root,
                data.get("name"),
                data.get("skills"),
                data.get("agents"),
                empty=data.get("empty") is True,
                practice=practice,
                expected=data.get("sources"),
            )
        }
    if route == "project":
        return {"project": library.associate(root, project(data.get("project")))}
    if route in ("verify", "undo"):
        rid = library.identifier(data.get("record_id"))
        record = load_change_record(root, rid)
        base = (
            project(record.project)
            if record.scope == "profile"
            else direct_base(root, record.scope, record.project, practice)
        )
        if record.id != rid or str(base) != record.project or record.rolled_back_at:
            raise ValueError("该分发记录已撤销或范围不可用。")
        if (
            route == "undo"
            and record.scope == "global"
            and data.get("confirm_global") is not True
        ):
            raise ValueError("请再次确认要撤销全局安装。")
        plan = load_install_plan(root, library.identifier(record.plan_id))
        from .state import payload_hash

        if (
            plan.id != record.plan_id
            or plan.scope != record.scope
            or plan.plan_hash
            != payload_hash(asdict(plan), exclude={"plan_hash", "approval"})
        ):
            raise ValueError("原计划已改变，请核对。")
        if plan.scope != "profile":
            for action in plan.actions:
                dest = check_destination(
                    root,
                    base,
                    action.adapter,
                    Path(action.source),
                    Path(action.destination).name,
                )
                if str(dest) != action.destination:
                    raise ValueError("入口与代理目录不一致。")
        expected = [
            {"path": a.destination, "source": a.source}
            for a in plan.actions
            if a.action == "create"
        ]
        # Match exactly what this platform creates, including the junction marker.
        # Never infer a trusted link type from the mutable change record.
        if os.name == "nt":
            for created in expected:
                created["link_type"] = "junction"
        if (
            plan.project != record.project
            or plan.plan_hash != record.plan_hash
            or expected != record.created
            or [
                {"path": a.destination, "source": a.source}
                for a in plan.actions
                if a.action == "keep"
            ]
            != record.unchanged
            or any(
                not Path(i["path"]).is_relative_to(record.project)
                or ".." in Path(i["path"]).parts
                for i in expected
            )
        ):
            raise ValueError("安装记录与原计划不一致，已停止。")
        if route == "verify":
            return {"verification": asdict(verify_change_record(root, rid))}
        return {"record": asdict(undo_change_record(root, rid))}
    if route == "install-plan":
        status, body = serve.create_profile_plan(
            root, str(project(data.get("project"))), data.get("profile")
        )
    elif route == "apply-plan":
        plan_id = library.identifier(data.get("plan_id"))
        plan = load_install_plan(root, plan_id)
        if (
            plan.id != plan_id
            or str(project(plan.project)) != plan.project
            or plan.requires_global_approval
        ):
            raise ValueError("项目已变化，请重新核对。")
        if plan.approval.get("status") == "approved":
            raise ValueError("计划已执行，请刷新项目。")
        status, body = serve.apply_profile_plan(root, plan_id)
        if body.get("record", {}).get("status") == "verification_failed":
            raise ValueError("安装后验证失败，请先检查操作记录。")
    else:
        raise ValueError("未知操作。")
    if status != 200:
        raise ValueError(body.get("error", "操作失败"))
    return body


def handler(root, project=None, practice=False):
    lock = threading.Lock()
    screening = threading.Lock()
    updating_usage = threading.Lock()
    recent = {}
    base = handler_for(root, project, home=root.parent if practice else None)

    class Studio(base):
        def do_GET(self):
            if not self.local():
                return self.reply({}, 403)
            if self.path == "/api/state":
                try:
                    with lock:
                        state = snapshot(root, project, practice)
                        valid = {
                            i["id"]: i["version"]["digest"]
                            for i in state["catalog"]["items"]
                            if i["available"]
                        }
                        for key in list(recent):
                            if key not in valid or recent[key]["version"] != valid[key]:
                                del recent[key]
                        state["security_checks"] = recent.copy()
                    return self.reply(state)
                except (
                    SystemExit,
                    ValueError,
                    KeyError,
                    TypeError,
                    AttributeError,
                    OSError,
                    RuntimeError,
                ):
                    return self.reply(
                        {"error": "配置无法读取，请核对注册表、套装与项目台账。"}, 400
                    )
            if self.path in ("/inspect", "/inspect/", "/usage"):
                self.send_response(302)
                self.send_header(
                    "Location", "/#usage" if self.path == "/usage" else "/#library"
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if self.path in (
                "/",
                "/studio.css",
                "/studio.js",
                "/discover.js",
                "/handoff.js",
                "/study.js",
                "/alerts.js",
                "/personal.js",
            ):
                name, mime = {
                    "/": ("studio.html", "text/html"),
                    "/studio.css": ("studio.css", "text/css"),
                    "/studio.js": ("studio.js", "text/javascript"),
                    "/discover.js": ("discover.js", "text/javascript"),
                    "/handoff.js": ("handoff.js", "text/javascript"),
                    "/study.js": ("study.js", "text/javascript"),
                    "/alerts.js": ("alerts.js", "text/javascript"),
                    "/personal.js": ("personal.js", "text/javascript"),
                }[self.path]
                return self.reply((WEB / name).read_bytes(), mime=mime)
            super().do_GET()

        def do_POST(self):
            if self.path in ("/api/scan", "/api/cancel"):
                return super().do_POST()
            if not self.local() or self.headers.get("X-Skill-Hub") != "studio":
                return self.reply({"error": "仅接受本机工作台请求。"}, 403)
            if not self.path.startswith("/api/"):
                return self.reply({}, 404)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if (
                    not 0 < size <= 65536
                    or self.headers.get_content_type() != "application/json"
                ):
                    raise ValueError("请求格式无效。")
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError("参数无效。")
                if self.path == "/api/usage-refresh":
                    with updating_usage:
                        response = manage(
                            root,
                            "usage-refresh",
                            data,
                            practice,
                            startup_project=project,
                        )
                    return self.reply({"ok": True, **response})
                if self.path == "/api/security-check":
                    # Check a small group outside the installation lock. Never accept paths.
                    if practice:
                        raise ValueError("练习模式不运行安全体检。")
                    with screening:
                        with lock:
                            selected = snapshot(root, project, practice)
                        results = security_group(selected, data)
                        with lock:
                            recent.update(results)
                    return self.reply({"ok": True, "security_checks": results})
                if self.path == "/api/pick-project":
                    return self.reply(
                        {"ok": True, **pick_project(root, practice, data)}
                    )
                if self.path in {
                    "/api/market-search",
                    "/api/market-preview",
                    "/api/market-camp",
                }:
                    result = manage(root, self.path[5:], data, practice)
                    return self.reply({"ok": True, **result})
                with lock:
                    result = manage(
                        root, self.path[5:], data, practice, startup_project=project
                    )
                    if self.path == "/api/study-audit":
                        recent.pop(data["item"], None)
                        recent.update(result.get("security_checks", {}))
                self.reply({"ok": True, **result})
            except (SystemExit, ValueError) as exc:
                self.reply({"ok": False, "error": str(exc)}, 400)
            except (
                OSError,
                KeyError,
                TypeError,
                RuntimeError,
                AttributeError,
                zipfile.BadZipFile,
            ):
                self.reply(
                    {
                        "ok": False,
                        "error": "无法完成，请检查目录、配置、写入权限或下载内容。",
                    },
                    400,
                )

    return Studio


def practice_paths():
    """Seed two example sources, never any assignments or links."""
    base = Path.home().resolve() / ".skillhub-practice"
    for part in (base, base / "hub", base / "练习项目", base / "示例来源"):
        if fslinks.is_link(part):
            raise ValueError("练习目录不能是链接。")
        part.mkdir(exist_ok=True, mode=0o700)
    for name, desc in (
        ("meeting-notes", "把会议记录整理为结论与待办"),
        ("copy-check", "检查文案中的错别字"),
    ):
        folder = base / "示例来源" / name
        if fslinks.is_link(folder):
            raise ValueError("练习来源不能是链接。")
        folder.mkdir(exist_ok=True)
        path = folder / "SKILL.md"
        if not path.exists():
            with path.open("x", encoding="utf8") as f:
                f.write(
                    f"---\nname: {name}\ndescription: {desc}\n---\n\n{desc}，只输出建议，不改动文件。\n"
                )
    return base / "hub", base / "练习项目"
