"""Local Skill directories supported by the workbench. No host is launched."""


from . import fslinks
from pathlib import Path

NAMES = {
    "codex": "Codex",
    "claude-code": "Claude Code",
    "workbuddy": "WorkBuddy",
    "antigravity": "Antigravity（反重力）",
    "kimi-code": "Kimi Code",
    "grok-build": "Grok Build",
    "gemini-cli": "Gemini CLI",
    "hermes": "Hermes Agent",
}
PRACTICE = ("codex", "claude-code")
MANUAL = {"grok-bot": "Grok Bot", "kimi-work": "Kimi Work"}
GLOBAL = {
    "codex": ".agents/skills",
    "claude-code": ".claude/skills",
    "workbuddy": ".workbuddy/skills",
    "antigravity": ".gemini/config/skills",
    "kimi-code": ".kimi-code/skills",
    "grok-build": ".grok/skills",
    "gemini-cli": ".gemini/skills",
    "hermes": ".hermes/skills",
}
PROJECT = {k: v for k, v in GLOBAL.items() if k != "hermes"}
PROJECT.update(workbuddy=".codebuddy/skills", antigravity=".agents/skills")
EXTRA_READS = {
    "global": [
        ("codex", ".codex/skills"),
        ("antigravity", ".gemini/antigravity-cli/skills"),
    ],
    "project": [("workbuddy", ".workbuddy/skills")],
}
RESERVED = {
    Path(p).parts[0] for p in (*GLOBAL.values(), *PROJECT.values(), ".codex/skills")
}


def shared_readers(relative, scope):
    if Path(relative).as_posix() == ".agents/skills":
        return ["antigravity", "kimi-code", "gemini-cli"] + (
            ["grok-build"] if scope == "global" else []
        )
    if Path(relative).as_posix() == ".claude/skills":
        return ["grok-build"]
    return []


def supported(scope, practice=False):
    if practice:
        return PRACTICE if scope == "project" else ()
    return tuple(GLOBAL if scope == "global" else PROJECT)


def install_dir(root, name, scope):
    """Use a fixed global allowlist and respect the two existing project adapters."""
    from .config import load_adapter

    defaults = GLOBAL if scope == "global" else PROJECT
    if name not in defaults:
        raise ValueError("该 Agent 不支持此范围的本地软链接安装。")
    if name not in PRACTICE and scope == "global":
        return Path(defaults[name])
    rel = load_adapter(root, name).entrypoint
    if rel.as_posix() != defaults[name] and (scope == "global" or name not in PRACTICE):
        raise ValueError("请核对 Agent 的标准安装位置。")
    return rel


def scan_dirs(root, scope, practice):
    from .config import load_adapter

    result = {}
    for name in supported(scope, practice):
        if name in PRACTICE:
            if not (root / "adapters" / f"{name}.yaml").is_file():
                continue
            relative = load_adapter(root, name).entrypoint.as_posix()
        else:
            relative = (GLOBAL if scope == "global" else PROJECT)[name]
        result.setdefault(relative, name)
    if not practice:
        for name, relative in EXTRA_READS[scope]:
            result.setdefault(relative, name)
    return [(name, relative) for relative, name in result.items()]


def children(folder, agent):
    for item in sorted(folder.iterdir()):
        if item.name.startswith("."):
            continue
        if (
            agent == "hermes"
            and not fslinks.is_link(item)
            and item.is_dir()
            and not (item / "SKILL.md").exists()
        ):
            for skill in sorted(item.iterdir()):
                if not skill.name.startswith(".") and (
                    fslinks.is_link(skill) or (skill / "SKILL.md").is_file()
                ):
                    yield skill
        elif item.is_dir() or fslinks.is_link(item) or agent != "hermes":
            yield item
