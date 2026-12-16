"""Skill Engineering is optional. Only the host chooses the tool and the input set."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from . import study

MAX_FILES = 500
MAX_BYTES = 12 * 1024 * 1024
VERIFY = {
    "static": "重新体检，再用一条应该触发和一条不应触发的请求核对边界。",
    "structure": "重新体检，核对入口引用、目录和契约是否一致。",
    "security": "检查涉及的权限和数据去向。重新体检，人工确认后再考虑使用。",
    "behavior-risk": "在副本中核对正常、缺失输入和中断三种情况是否符合预期。",
}
TOOL_ERRORS = (
    OSError,
    RuntimeError,
    subprocess.SubprocessError,
    KeyError,
    ValueError,
    TypeError,
    AttributeError,
)


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def run_tool(source, docs, *, audit=False):
    binary = Path(os.environ["SKILLHUB_ENGINEERING_CLI"])
    if not binary.is_absolute() or binary.resolve().is_relative_to(source):
        raise ValueError("只支持单独配置的 Skill Engineering。")
    with tempfile.TemporaryDirectory(prefix="skill-study-") as tmp:
        base = Path(tmp).resolve() / "selected"
        for name, text in docs.items():
            file = base / name
            if not file.is_relative_to(base) or ".." in file.parts:
                raise ValueError("文件不在 Skill 目录内。")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
        args = (
            ["audit", str(base), "--profile", "personal"]
            if audit
            else ["lint", str(base)]
        )
        result = subprocess.run(
            [str(binary), *args, "--json"],
            cwd=tmp,
            env={
                "PATH": os.defpath,
                "PYTHONNOUSERSITE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "HOME": tmp,
                "PYTHONUTF8": "1",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=15 if audit else 5,
            check=False,
        )
        if result.returncode not in {0, 1} or len(result.stdout) > 2000000:
            raise ValueError("检查未完成。")
        data = json.loads(result.stdout)
        errors = data["failures" if audit else "errors"]
        warnings = data["warnings"]
        if not (
            isinstance(errors, int)
            and isinstance(warnings, int)
            and min(errors, warnings) >= 0
            and isinstance(data["issues"], list)
            and len(data["issues"]) == errors + warnings
        ):
            raise ValueError("缺少完整检查结果。")
        if audit and (
            data["target"] != str(base)
            or data["profile"] != "personal"
            or (errors > 0) != (result.returncode == 1)
        ):
            raise ValueError("体检来源或结果不一致。")
        return base, data


def advice(rule, reason, tip):
    """Retain variable evidence in translated diagnostics. Pass unfamiliar findings through."""
    if rule == "DOC202":
        fields = {
            "name": "名称",
            "kind": "类型",
            "inputs": "输入",
            "outputs": "输出",
            "stops": "停止条件",
            "forbidden": "禁止操作",
        }
        missing = re.fullmatch(r"contract is missing fields: ([a-z_, ]+)\.", reason)
        if missing:
            keys = [k.strip() for k in missing[1].split(",")]
            return (
                "契约缺少字段 " + "、".join(keys) + "。",
                "对照主文件，补充" + "、".join(fields.get(k, k) for k in keys) + "。",
            )
    if rule in {"SKILL020", "SKILL120"}:
        return (
            "主文件较长，触发和执行流程容易被细节淹没。",
            "把一个长示例移到 references 目录，在原位置写明何时需要阅读它并链接过去。",
        )
    return {
        "SKILL121": (
            "入口包含较多限制条件，需要核对规则之间是否冲突。",
            "保留必要的停止条件，把可重复验证的规则整理成测试用例。",
        ),
        "DOC201": (
            "本次扫描没有找到 skill.contract.yaml。",
            "先列出输入、输出、停止条件和禁止操作。流程较复杂时，可将这些约定单独写入 skill.contract.yaml。",
        ),
        "DOC203": (
            "内部步骤使用了 SKILL.md，可能被当成独立技能。",
            "若只供内部使用，可将步骤文件改名为 INSTRUCTIONS.md，同步更新主文件里的引用。",
        ),
        "DOC204": (
            "主文件没有写明何时查阅 references 目录。",
            "在需要查资料的步骤中写明使用条件，并链接到具体文件。",
        ),
        "DOC205": (
            "主文件没有说明脚本承担的工作。",
            "在对应步骤写清脚本的输入、结果与核对方法。",
        ),
        "DOC206": (
            "本次检查没有识别到覆盖关键行为的回归用例。",
            "在 tests.regression_cases 中列出正常输入和缺少信息两种情况，写明各自的预期结果。",
        ),
    }.get(rule, (reason, tip))


def summary(data, base, docs):
    security = data["security"]
    if security["status"] not in {"clear", "review", "blocked"}:
        raise ValueError("缺少风险检查。")
    findings = []
    for issue in data["issues"]:
        path = Path(issue["path"])
        if path.is_absolute():
            path = path.relative_to(base)
        name = str(path)
        if ".." in path.parts or issue["level"] not in {"FAIL", "WARN"}:
            raise ValueError("问题位置不明确。")
        number = issue.get("line")
        if (
            not isinstance(number, int)
            or number < 1
            or number > docs.get(name, "").count("\n") + 1
        ):
            number = None
        layer = issue["layer"]
        rule = issue["rule_id"]
        reason = issue["message"].replace(str(base), "当前 Skill")[:360]
        tip = (
            issue.get("hint") or "对照原文确认这条规则是否适用，再在副本上做最小调整。"
        ).replace(str(base), "当前 Skill")[:360]
        reason, tip = advice(rule, reason, tip)
        findings.append(
            dict(
                rule=rule,
                level=issue["level"],
                security=layer == "security",
                path=name if name in docs else None,
                line=number,
                location=name if name != "." else "整个目录",
                reason=reason,
                tip=tip,
                verify=VERIFY.get(
                    layer, "修改副本后重新体检，用原任务和一个反例核对结果。"
                ),
            )
        )
    if sum(x["level"] == "FAIL" for x in findings) != data["failures"]:
        raise ValueError("体检明细与总数不一致。")
    findings.sort(key=lambda i: (not i["security"], i["level"] != "FAIL"))
    domains = sorted(
        {
            x["host"]
            for x in security["links"]
            if re.fullmatch(r"[A-Za-z0-9.-]{1,253}", x["host"])
        }
    )
    score = data["score"]
    dimensions = [
        dict(label=d["label"], score=d["score"], findings=d.get("findings", [])[:6])
        for d in score["dimensions"]
    ]
    if not dimensions or not all(
        isinstance(n, int) and 0 <= n <= 100
        for n in [score["total"], *(d["score"] for d in dimensions)]
    ):
        raise ValueError("结构评分不完整。")
    return dict(
        status="checked",
        security=security["status"],
        domains=domains,
        scanned=security["scanned_files"],
        score=score["total"],
        dimensions=dimensions,
        coverage=data["assessment"]["coverage_percent"],
        issues=findings,
        failures=data["failures"],
        warnings=data["warnings"],
    )


def inspect(source, expected):
    main = study.read(source, "SKILL.md")
    if digest(main) != expected:
        raise ValueError("主文件有变化，请重新打开 Skill 详解。")
    if not os.environ.get("SKILLHUB_ENGINEERING_CLI"):
        return {"status": "missing"}
    view = study.outline(source)
    docs = {"SKILL.md": main}
    size = len(main.encode())
    skipped = view["omitted"]
    for item in view["files"]:
        path = item["path"]
        if path == "SKILL.md":
            continue
        if item.get("reason"):
            skipped += 1
            continue
        if item["kind"] == "folder":
            continue
        if len(docs) >= MAX_FILES or size + item["size"] > MAX_BYTES:
            skipped += 1
            continue
        try:
            text = study.read(source, path)
        except ValueError:
            skipped += 1
            continue
        size += len(text.encode())
        if size > MAX_BYTES:
            skipped += 1
            continue
        docs[path] = text
    try:
        base, data = run_tool(source, docs, audit=True)
        report = summary(data, base, docs)
    except TOOL_ERRORS:
        return {"status": "unavailable"}
    if digest(study.read(source, "SKILL.md")) != expected:
        raise ValueError("体检期间主文件有变化，请重新打开 Skill 详解。")
    report.update(
        source=str(source),
        digest=expected,
        files=len(docs),
        skipped=skipped,
        partial=bool(skipped or view["truncated"]),
        truncated=view["truncated"],
    )
    return report
