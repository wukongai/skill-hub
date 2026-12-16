"""Build a local, source-linked lesson. The selected Skill is always data."""

import os
from pathlib import Path
import re

import yaml

from . import study, study_audit

MAIN = "SKILL.md"
CONTRACT = "skill.contract.yaml"
META = (MAIN, CONTRACT, "agents/openai.yaml")
ROLES = {
    "scripts": ("脚本", "具体的计算、转换或校验逻辑"),
    "references": ("参考资料", "按需查阅的规则、背景和范例"),
    "stages": ("流程阶段", "分阶段的指令和交接条件"),
    "workflows": ("工作流", "任务的执行步骤和分支"),
    "templates": ("模板", "结果的字段与排版"),
    "assets": ("输出模板与素材", "交付时使用的样板、图片或其他素材"),
    "tests": ("测试", "用于对照修改前后的样例和预期"),
    "examples": ("示例", "观察输入与输出如何对应"),
    "agents": ("Agent 配置", "展示名称、默认提示或宿主配置"),
    "skills": ("子技能", "单独的技能目录，是否调用要看入口"),
}
HINTS = {
    "SKILL001": "给主文件补充名称和触发描述。",
    "SKILL010": "给 Skill 设置稳定的名称。",
    "SKILL011": "名称可用小写字母、数字和短横线。",
    "SKILL012": "在 description 中写清什么时候使用它。",
    "SKILL020": "主文件偏长。保留流程，把长示例和细则拆到参考资料。",
    "SKILL120": "把多种写法和长例子放入参考资料，入口只写选择条件。",
    "SKILL101": "缩短触发描述，实施细节移到正文。",
    "SKILL121": "限制条件较多。检查哪些能通过脚本或测试验证。",
}


def clip(text, size=168):
    text = " ".join(text.split())
    return text[:size].rstrip() + "…" if len(text) > size else text


def evidence(text, line=1, path=MAIN, **extra):
    return dict(text=clip(text), line=line, path=path, **extra)


def scalar_names(value, *, first=False):
    """Show declared names from simple lists and structured contracts."""
    items = value.value if isinstance(value, yaml.SequenceNode) else [value]
    names = []
    for item in items[:5]:
        if isinstance(item, yaml.MappingNode):
            item = next(
                (
                    v
                    for k, v in item.value
                    if isinstance(k, yaml.ScalarNode) and k.value == "name"
                ),
                None,
            )
        if isinstance(item, yaml.ScalarNode) and item.value.strip():
            names.append(clip(item.value))
    if not names:
        return ""
    if first:
        return names[0]
    return "、".join(names) + (" 等" if len(items) > 5 else "")


def fields(text, path, offset=0):
    """Read scalar/list declarations and their actual YAML lines, without constructors."""
    try:
        mapping = yaml.compose(text, Loader=yaml.BaseLoader)
    except (yaml.YAMLError, RecursionError):
        return {}
    result = {}
    if not isinstance(mapping, yaml.MappingNode):
        return result
    for key, value in mapping.value:
        if not isinstance(key, yaml.ScalarNode):
            continue
        if key.value == "triggers" and isinstance(value, yaml.MappingNode):
            for k, v in value.value:
                if isinstance(k, yaml.ScalarNode) and k.value in {
                    "use_when",
                    "do_not_use_when",
                }:
                    examples = scalar_names(v)
                    if examples:
                        result[k.value] = evidence(
                            examples,
                            offset + k.start_mark.line + 1,
                            path,
                            example=scalar_names(v, first=True),
                        )
            continue
        if key.value not in {
            "name",
            "description",
            "trigger",
            "purpose",
            "inputs",
            "outputs",
            "stops",
            "kind",
        }:
            continue
        if key.value in {"description", "purpose"} and isinstance(
            value, yaml.ScalarNode
        ):
            if value.value.strip():
                result[key.value] = dict(
                    text=value.value.strip(),
                    line=offset + key.start_mark.line + 1,
                    path=path,
                )
            continue
        text = scalar_names(value)
        if text.strip():
            result[key.value] = evidence(text, offset + key.start_mark.line + 1, path)
    return result


def engineering(source, documents, practice):
    """Only use an operator-specified executable and three isolated lint inputs."""
    binary = os.environ.get("SKILLHUB_ENGINEERING_CLI")
    if practice or not binary:
        return {"status": "practice" if practice else "missing"}
    try:
        base, data = study_audit.run_tool(source, documents)
        issues = []
        for issue in data["issues"][:6]:
            path = str(Path(issue["path"]).relative_to(base))
            if path not in documents:
                continue
            rule = issue["rule_id"]
            line = issue.get("line") or 1
            if not isinstance(line, int) or line < 1:
                line = 1
            tip = HINTS.get(rule) or issue.get("hint") or issue["message"]
            issues.append(evidence(tip, line, path, rule=rule))
        return dict(
            status="checked",
            errors=data["errors"],
            warnings=data["warnings"],
            issues=issues,
            files=list(documents),
        )
    except study_audit.TOOL_ERRORS:
        return {"status": "unavailable"}


def clean(line):
    text = re.sub(r"\[([^\]]{1,128})\]\([^)]{1,256}\)", r"\1", line)
    return text.replace("**", "").replace(chr(96), "").strip(" #\t")


def linked(text, paths):
    """Resolve named files in the safe outline only, never open a link as a URL."""
    # Keep paths with spaces in explicit Markdown links and inline code. Also
    # recognise local paths used as arguments, not fragments of external URLs.
    tokens = []
    for match in re.finditer(r"\]\(<?([^\r\n)#>]{1,256})|`([^`\r\n]{1,256})`", text):
        tokens.append(match[1] or match[2])
    for match in re.finditer(
        r"""(?:^|[\s"'(`=，。；：（])(?:\./)?([\w.-]+/[\w./-]{1,250})""", text
    ):
        tokens.append(match[1].rstrip("."))
    links = []
    for token in tokens:
        name = token.removeprefix("./")
        if name in paths and name != MAIN and name not in links:
            links.append(name)
    return links[:20]


def extract(doc, paths):
    lines = doc.splitlines()
    front, start = {}, 0
    if lines and lines[0].strip("\ufeff ") == "---":
        try:
            end = lines.index("---", 1)
            start = end + 1
            front = fields("\n".join(lines[1:end]), MAIN, 1)
        except ValueError:
            pass
    steps, ordered, features, headings = [], [], [], []
    body, sections, uses = None, [], []
    in_comment = False
    first = None
    section = ""
    fence = ""
    section_step = None
    section_entry = None
    for n, raw in enumerate(lines[start:], start + 1):
        line = raw.strip()[:1200]
        if line.startswith(("```", "~~~")):
            if not fence:
                fence = line[:3]
            elif line.startswith(fence):
                fence = ""
            continue
        if fence or not line:
            continue
        if in_comment or line.startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if body is None:
            body = evidence(clean(line), n)
        refs = linked(line, paths)
        for path in refs:
            if len(uses) < 201:
                uses.append(evidence(clean(line), n, file=path))
        if line.startswith("|"):
            continue
        header = re.match(r"^#{1,6}\s+(.+)", line)
        if header:
            section = clean(header[1])
            section_step = None
            data = evidence(section, n, links=refs[:5])
            section_entry = data
            if line.startswith("##"):
                sections.append(data)
            if re.match(
                r"^(?:step|phase|stage|步骤|阶段)\s*[\d一二三四五六七八九十]|^第.{1,4}步",
                section,
                re.I,
            ):
                steps.append(data)
                section_step = data
            elif line.startswith("## "):
                headings.append(data)
            continue
        if section_entry is not None and not section_entry.get("detail"):
            section_entry["detail"] = clip(clean(line), 108)
            section_entry["links"] = list(dict.fromkeys(section_entry["links"] + refs))[
                :5
            ]
        if section_step is not None:
            section_step["links"] = list(dict.fromkeys(section_step["links"] + refs))[
                :5
            ]
        bullet = re.match(r"^(?:[-+*]|\d+[.、)])\s+(.+)", line)
        labelled = re.match(r"^(?:step|步骤|阶段|phase)\s*\d+|^第.{1,4}步", line, re.I)
        data = evidence(clean(bullet[1] if bullet else line), n, links=refs[:5])
        if not first and not bullet:
            first = data
        if (
            re.search(
                r"职责|功能|能力|路由|用法|features|capabilities|commands|routing",
                section,
                re.I,
            )
            and bullet
        ):
            features.append(data)
        elif labelled:
            steps.append(data)
        elif (
            bullet
            and line[0].isdigit()
            and not re.search(
                r"禁止|条件|边界|输出|测试|状态|参考|约束|限制|注意|示例|清单|规则|规范|验收|安全|要求|文献|附录|requirements|example|rules|output|tests|constraints|references|policies",
                section,
                re.I,
            )
        ):
            ordered.append(data)
        elif bullet and re.search(r"工作流|步骤|workflow|process", section, re.I):
            ordered.append(data)
    card = dict(
        name=front.get("name"),
        description=front.get("description"),
        body=body,
        sections=sections[:32],
    )
    return (
        front,
        first,
        (steps or ordered),
        (features or headings),
        bool(features),
        card,
        uses,
        len(sections) > 32,
    )


def file_notes(source, uses):
    """Sample descriptions and headings in directly referenced, readable files."""
    notes = {}
    paths = list(dict.fromkeys(e["file"] for e in uses))
    for path in paths[:40]:
        script = path.startswith("scripts/") or Path(path).suffix.lower() in {
            ".py",
            ".sh",
            ".js",
            ".ts",
            ".tsx",
            ".mjs",
            ".rb",
            ".ps1",
        }
        if not script and Path(path).suffix.lower() not in {".md", ".mdx", ".txt"}:
            continue
        try:
            lines = study.read(source, path)[:12000].splitlines()
        except ValueError:
            continue
        found = []
        fence = ""
        for n, raw in enumerate(lines[:160], 1):
            line = raw.strip()[:400]
            if script:
                if not line or line.startswith(
                    ("#!", "// @", "/*!", "# -*-", "# coding")
                ):
                    continue
                # Read only the introductory comment or docstring, never import a script.
                match = re.match(
                    r"""^(?:[rRuU]?['"]{3}|#\s+|//\s+|/\*\*?\s*)(.*)""", line
                )
                if match:
                    text = match[1].strip("\"' */")
                    if not text:
                        continue
                    found.append(evidence(text, n, path))
                break
            if line.startswith(("```", "~~~")):
                if not fence:
                    fence = line[:3]
                elif line.startswith(fence):
                    fence = ""
                continue
            if not fence and re.match(r"^#{1,4}\s+\S", raw):
                found.append(evidence(clean(line), n, path))
                if len(found) >= 4:
                    break
        if found:
            notes[path] = found
    return notes


def function_examples(source, scripts, usage):
    """Locate illustrative definitions. Never import code or claim a runtime call graph."""
    paths = list(
        dict.fromkeys(
            [p for entry in usage for p in entry["links"] if p in scripts] + scripts
        )
    )
    points = []
    for path in paths[:10]:
        if len(points) >= 16:
            break
        suffix = Path(path).suffix.lower()
        if suffix not in {".py", ".js", ".mjs", ".ts", ".tsx"}:
            continue
        try:
            lines = study.read(source, path)[:64000].splitlines()
        except ValueError:
            continue
        for index, line in enumerate(lines):
            declaration = re.match(
                r"^(?:export +)?(?:async +)?(?:def|function) +([a-zA-Z][a-zA-Z0-9_]*) *\(",
                line[:256],
            )
            if not declaration:
                continue
            label = declaration[1]
            hint = ""
            if suffix == ".py" and index + 1 < len(lines):
                doc = lines[index + 1].strip()
                if doc.startswith(('"""', "'" * 3)):
                    hint = doc[3:].split(doc[:3], 1)[0]
            if not hint and index:
                previous = lines[index - 1].strip()
                if previous.startswith(("# ", "// ")):
                    hint = previous.lstrip("#/ ")
            points.append(
                evidence(
                    hint or "找到函数定义，具体行为请对照参数和返回值。",
                    index + 1,
                    path,
                    name=label,
                )
            )
            if len(points) >= 16:
                break
    return points


def teaching_points(front, steps, features, declared, contract, groups):
    """Tie each learning exercise to a declaration present in the current source."""
    result = []

    def point(title, ref, exercise, related=None):
        result.append(
            dict(
                title=title,
                path=ref["path"],
                line=ref["line"],
                text=exercise,
                related=related,
            )
        )

    allowed = contract.get("use_when") or front.get("trigger")
    excluded = contract.get("do_not_use_when")
    if allowed and excluded:
        point(
            "触发条件",
            allowed,
            f"作者区分了适用和排除场景。适用示例是“{clip(allowed.get('example', allowed['text']), 72)}”，排除示例是“{clip(excluded['example'], 72)}”。给自己的 Skill 写触发条件时，也可以配一组正反例。",
        )
    elif "description" in front:
        point(
            "触发条件",
            front["description"],
            "作者用 description 说明用途。想让自己的 Skill 更容易被正确选中，可以同时写出适用场景和容易混淆的反例。",
        )
    if "inputs" in contract and "outputs" in contract:
        point(
            "从输入到交付",
            contract["inputs"],
            f"作者声明了输入“{clip(contract['inputs']['text'], 64)}”和输出“{clip(contract['outputs']['text'], 64)}”。读下面的流程时，可用一份输入逐步核对每个输出是怎样产生的。",
        )
    if steps:
        first = steps[0]
        if len(steps) > 1:
            point(
                "步骤如何衔接",
                first,
                f"主文件先写“{clip(first['text'], 64)}”，下一步是“{clip(steps[1]['text'], 64)}”。借用这段流程时，先核对第二步需要的信息是否在第一步就能得到。",
                steps[1]["path"] if steps[1]["path"] != first["path"] else None,
            )
        else:
            point(
                "入口动作",
                first,
                f"第一步是“{clip(first['text'], 60)}”。把它需要的信息写成输入清单，再为缺少信息的情况补一条处理规则。",
            )
    if declared and features:
        route = features[0]
        point(
            "功能如何选择",
            route,
            f"主文件单列了“{clip(route['text'], 72)}”等 {len(features)} 项功能。功能清单说明可以做哪些事，执行顺序还要看流程和触发条件。",
        )
    linked_entry = next(
        (entry for entry in steps + features if entry.get("links")), None
    )
    if linked_entry:
        path = linked_entry["links"][0]
        role = path.split("/")[0]
        task = ROLES.get(role, ("", "具体细节"))[1]
        point(
            "主文件怎样分工",
            linked_entry,
            f"这里引用了 {path}。这个目录通常存放{task}。可以借鉴这种写法，在主文件说明何时使用它，把细节保留在相关文件里。",
            path,
        )
    if "outputs" in contract:
        tests = groups.get("tests", [])
        point(
            "怎样判断做完了",
            contract["outputs"],
            f"对照声明的交付物“{clip(contract['outputs']['text'], 64)}”，检查哪些结果可以逐项验证。",
            tests[0] if tests else None,
        )
    return result


def explain(source, *, practice=False):
    view = study.outline(source)
    paths = [
        x["path"] for x in view["files"] if x["kind"] == "file" and not x.get("reason")
    ]
    docs = {}
    for name in META:
        if name in paths:
            try:
                docs[name] = study.read(source, name)
            except ValueError:
                pass
    if MAIN not in docs:
        raise ValueError("主文件无法预览，暂不能解读。可在文件夹中查看其余文件。")
    front, first, steps, features, declared, card, uses, sections_limited = extract(
        docs[MAIN], set(paths)
    )
    contract = fields(docs.get(CONTRACT, ""), CONTRACT)
    purpose = front.get("description") or contract.get("purpose") or first
    facts = []
    for label, data in [
        ("何时使用", front.get("trigger") or contract.get("use_when")),
        ("不适用", contract.get("do_not_use_when")),
        ("输入", contract.get("inputs")),
        ("输出", contract.get("outputs")),
        ("停止条件", contract.get("stops")),
    ]:
        if data:
            facts.append(dict(data, label=label))
    groups = {}
    for name in paths:
        group = name.split("/")[0]
        if group in ROLES:
            groups.setdefault(group, []).append(name)
        elif "/" not in name and name.endswith((".py", ".js", ".sh", ".ts")):
            groups.setdefault("scripts", []).append(name)
    roles = [
        dict(name=ROLES[group][0], detail=ROLES[group][1], paths=files)
        for group, files in groups.items()
    ]
    functions = function_examples(source, groups.get("scripts", []), steps + features)
    edits = []

    def suggest(title, detail, verify, target):
        edits.append(
            evidence(detail, target["line"], target["path"], title=title, verify=verify)
        )

    root = evidence("", 1)
    suggest(
        "调整触发条件",
        "修改 description，写明适用场景和一个容易误触发的反例。"
        if "description" in front
        else "在主文件顶部补充 description，写出适用范围。",
        "用一条应该触发和一条不应触发的请求对照。",
        front.get("description", root),
    )
    if steps:
        suggest(
            "给流程增加一步",
            f"在“{clip(steps[0]['text'], 38)}”前加一次输入检查。缺少信息时先询问，补全后再继续。",
            "走一遍正常流程，再试一次缺少输入的情形。",
            steps[0],
        )
    for key, title, tip, check in [
        (
            "templates",
            "改变输出样式",
            "试着在模板末尾加一个“待确认事项”栏目，再核对主文件中约定的格式。",
            "用同一份输入对比前后格式。",
        ),
        (
            "scripts",
            "改变处理逻辑",
            "先查调用处和参数，再改对应函数。",
            "在隔离副本中，用同一组样例核对输出和错误处理。",
        ),
        (
            "references",
            "调整判断规则",
            "先确认入口何时引用这份资料，再调整对应规则或例子。",
            "找一个临界例子，检查规则是否仍然清楚。",
        ),
        (
            "tests",
            "补充回归验证",
            "保留原有用例，增加一个覆盖本次修改的样例。",
            "分别核对新旧场景的预期结果。",
        ),
    ]:
        files = groups.get(key, [])
        if files:
            related = next(
                (
                    path
                    for step in steps + features
                    for path in step["links"]
                    if path in files
                ),
                files[0],
            )
            point = next((f for f in functions if f["path"] == related), None)
            if point:
                tip = f"先读 {point['name']} 的输入和返回值，再查调用处。只改一条规则，保留调用方需要的字段。"
            suggest(title, tip, check, point or evidence("", 1, related))
    if "outputs" in contract and "templates" not in groups:
        suggest(
            "改变交付内容",
            "先调整约定的输出，再检查正文与示例是否匹配。",
            "逐项检查结果中应有的字段。",
            contract["outputs"],
        )
    return dict(
        source=str(source),
        digest=study_audit.digest(docs[MAIN]),
        card=card,
        uses=uses[:200],
        file_notes=file_notes(source, uses),
        lessons=teaching_points(front, steps, features, declared, contract, groups),
        purpose=purpose,
        facts=facts,
        steps=steps[:80],
        features=features[:60],
        roles=roles,
        functions=functions,
        edits=edits,
        declared=declared,
        limited=view["truncated"]
        or sections_limited
        or len(uses) > 200
        or len(steps) > 80
        or len(features) > 60,
        engineering=engineering(source, docs, practice),
    )
