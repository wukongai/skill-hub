"""只读检测报告领域合同。

该模块把旧 inventory 输出规范化为可供 CLI 和后续 Workbench API 复用的快照。
它只读取配置和入口目录，不写入 Hub、项目或全局状态。
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from .inventory import build_inventory
from .state import new_id, now_iso

REPORT_SCHEMA_VERSION = "1"


def _evidence_status(classification: str) -> str:
    if classification == "broken":
        return "broken"
    if classification == "unknown":
        return "unknown"
    return "observed"


def _exposure_id(item: dict[str, Any]) -> str:
    """根据观察范围、adapter 和入口路径生成稳定的快照内 ID。"""
    return ":".join((str(item["scope"]), str(item["adapter"]), str(item["path"])))


def build_report(
    root: Path,
    project: Path | None = None,
    *,
    home: Path | None = None,
    report_id: str | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """构造一次只读报告；返回值可直接 JSON 序列化。"""
    inventory = build_inventory(root, project, home=home)

    assets = [
        {
            "id": item["key"],
            "display_name": item["display_name"],
            "source": item["source"],
            "source_exists": item["source_exists"],
            "profiles": list(item["profiles"]),
        }
        for item in inventory["registered_skills"]
    ]

    exposures: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    classification_counts: Counter[str] = Counter()
    for item in inventory["exposures"]:
        classification = str(item["classification"])
        status = _evidence_status(classification)
        exposure_id = _exposure_id(item)
        exposure = {
            "id": exposure_id,
            "scope": item["scope"],
            "adapter": item["adapter"],
            "name": item["name"],
            "path": item["path"],
            "target": item["target"],
            "kind": item["kind"],
            "classification": classification,
            "registry_key": item["registry_key"],
            "profiles": list(item["profiles"]),
            "evidence": [
                {
                    "kind": "filesystem-entrypoint",
                    "status": status,
                    "source": item["path"],
                }
            ],
        }
        exposures.append(exposure)
        classification_counts[classification] += 1
        if status in {"broken", "unknown"}:
            issues.append(
                {
                    "type": status,
                    "exposure_id": exposure_id,
                    "path": item["path"],
                    "message": (
                        "入口目标不存在。"
                        if status == "broken"
                        else "入口未能关联到登记 Skill。"
                    ),
                }
            )

    adapters = sorted({str(item["adapter"]) for item in inventory["exposures"]})
    adapters_from_config = sorted(
        path.stem for path in (root / "adapters").glob("*.yaml")
    )
    limitations = [
        "仅扫描已配置 adapter 的入口目录。",
        "未探测宿主是否真正识别入口。",
        "未扫描插件或 provider runtime。",
    ]
    summary = {
        "registered_assets": len(assets),
        "exposures": len(exposures),
        "broken": classification_counts.get("broken", 0),
        "direct": classification_counts.get("direct", 0),
        "unknown": classification_counts.get("unknown", 0),
        "profile_managed": classification_counts.get("profile-managed", 0),
        "registered_direct": classification_counts.get("registered-direct", 0),
        "global": sum(item["scope"] == "global" for item in exposures),
        "project": sum(item["scope"] == "project" for item in exposures),
    }
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "report_id": report_id or new_id("report"),
        "generated_at": generated_at or now_iso(),
        "mode": "local",
        "coverage": {
            "roots": inventory["scan_roots"],
            "adapters": adapters_from_config,
            "observed_adapters": adapters,
            "status": "partial",
            "limitations": limitations,
        },
        "assets": assets,
        "exposures": exposures,
        "summary": summary,
        "issues": issues,
    }


def format_report_text(report: dict[str, Any]) -> str:
    """将报告压缩成适合终端快速查看的摘要。"""
    coverage = report["coverage"]
    summary = report["summary"]
    lines = [
        f"报告:{report['report_id']}",
        f"生成时间:{report['generated_at']}",
        f"覆盖:{coverage['status']}",
        f"资产:{summary['registered_assets']}",
        f"入口:{summary['exposures']}",
        f"断链入口:{summary['broken']}",
        f"未知入口:{summary['unknown']}",
        f"扫描 adapter:{','.join(coverage['adapters']) or '无'}",
    ]
    if coverage["limitations"]:
        lines.append("限制:")
        lines.extend(f"- {item}" for item in coverage["limitations"])
    return "\n".join(lines)
