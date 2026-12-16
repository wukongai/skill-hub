"""可视化工作台 MVP 后端:本地 Web 仪表盘(零新依赖,只用标准库 http.server)。

本模块只做三件事:
  1. build_state(root)        —— 把台账 + 健康/漂移组装成 /api/state 的 JSON(纯计算,可单测)
  2. do_apply(root, ...)      —— 执行一次 apply + 登记台账,异常转可读错误(不让服务崩)
  3. make_handler / serve     —— ThreadingHTTPServer + 路由,前后端同源单端口

只读式复用 v0.1/v0.2 既有函数,不反向依赖 cli 的命令层逻辑。
"""

from __future__ import annotations

import json
import threading
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# 复用配置解析层(只读 + 台账登记)
from .config import (
    list_profiles,
    load_profile,
    load_registry,
    load_state,
    record_apply,
)

# 复用 CLI 的纯计算扫描层与 apply 实现(不重复实现 symlink 逻辑)
from .cli import apply_profile, now_stamp, project_summary, scan_links
from .install_planner import (
    apply_install_plan,
    create_install_plan,
    undo_change_record,
)
from .inventory import build_inventory
from .state import list_change_records, load_install_plan

# 前端单文件位置(随包分发)
WEB_DIR = Path(__file__).resolve().parent / "web"


# ---------------------------------------------------------------------------
# 数据组装:把台账 + 实时扫描结果结构化成 /api/state 的 JSON
# ---------------------------------------------------------------------------


def build_state(root: Path, *, with_inventory=True) -> dict:
    """组装 /api/state 响应。纯计算,无 http 依赖,便于单测。

    每个台账项目:
      - skills:该项目所有已应用 profile 的 enable 并集(应用意图视图)
      - health:真实 symlink 的 broken/foreign(scan_links)
      - drift :意图 vs 现实的 missing/extra(按 Agent 合并期望入口)
      - has_problem:broken>0 或 missing>0(与 CLI status 同义)
    """
    state = load_state(root)
    registry = load_registry(root)
    projects_raw = state.get("projects", {})

    projects: list[dict] = []
    for project_str in sorted(projects_raw):
        entry = projects_raw[project_str]
        project = Path(project_str)
        profile_names = list(entry.get("profiles", []))

        # 1) 健康:扫真实 symlink(只需扫一次,与 profile 无关)
        try:
            issues = scan_links(root, project)
            broken = sum(1 for i in issues if i.level == "broken")
            foreign = sum(1 for i in issues if i.level == "foreign")
        except OSError:
            if with_inventory:
                raise
            # The workbench reports inaccessible roots separately in catalog.coverage.
            broken = foreign = None
        try:
            total_missing, total_extra, enabled_keys = project_summary(root, project, profile_names)
        except OSError:
            if with_inventory:
                raise
            total_missing = total_extra = None
            enabled_keys = []

        # 3) 把 enable 的 key 展开成 registry 条目(应用意图视图)
        skills = []
        for key in enabled_keys:
            skill = registry.get(key)
            if skill is None:
                continue  # registry 已移除该 key,跳过
            skills.append(
                {
                    "key": key,
                    "display_name": skill.display_name,
                    "package": skill.package or "",
                    "category": skill.category or "",
                }
            )

        projects.append(
            {
                "path": project_str,
                "name": project.name,
                "profiles": profile_names,
                "last_apply": entry.get("last_apply"),
                "skills": skills,
                "health": {"broken": broken, "foreign": foreign},
                "drift": {"missing": total_missing, "extra": total_extra},
                "has_problem": broken is None or total_missing is None or broken > 0 or total_missing > 0,
            }
        )

    # 全部可选 profile,供卡片下拉
    profiles = [
        {
            "name": p.name,
            "enable_count": len(p.enable),
            "skills": p.enable,
            "adapters": p.adapters,
            "description": p.description or "",
        }
        for p in list_profiles(root)
    ]

    return {
        "root": str(root),
        "generated_at": now_stamp(),
        "projects": projects,
        "profiles": profiles,
        "inventory": build_inventory(root) if with_inventory else None,
    }


# ---------------------------------------------------------------------------
# 写操作:执行一次 apply,异常转可读错误(服务不崩)
# ---------------------------------------------------------------------------


def do_apply(root: Path, project_str: str, profile_name: str) -> tuple[int, dict]:
    """执行一次 apply 并登记台账。返回 (http_status, body)。

    安全契约(spec 决策 D-W2):
      - project 必须是台账已知项目(防任意路径写入)
      - profile 必须是 list_profiles 之一
    apply 内部任何 SystemExit(预检失败 / unknown skill)都转成 400 可读错误,不抛出。
    """
    state = load_state(root)
    if project_str not in state.get("projects", {}):
        return 400, {"ok": False, "error": f"项目不在台账中,拒绝部署: {project_str}"}

    valid_profiles = {p.name for p in list_profiles(root)}
    if profile_name not in valid_profiles:
        return 400, {
            "ok": False,
            "error": f"profile 不存在: {profile_name}(可用: {', '.join(sorted(valid_profiles)) or '无'})",
        }

    project = Path(project_str)
    try:
        profile = load_profile(root, profile_name)
        changed = apply_profile(root, profile, project, dry_run=False)
        record_apply(root, project, profile.name, now_stamp())
    except SystemExit as exc:
        # apply_profile 的预检失败 / collect_tasks 的 unknown skill 都走 SystemExit
        return 400, {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 —— 兜底:任何意外都转 JSON,不让服务崩
        return 500, {"ok": False, "error": f"部署时发生意外错误: {exc}"}

    msg = (
        f"已与 profile '{profile.name}' 对齐,无需变更"
        if changed == 0
        else f"已部署 profile '{profile.name}',变更 {changed} 个入口"
    )
    return 200, {"ok": True, "changed": changed, "message": msg}


def create_profile_plan(root: Path, project_str: str, profile_name: str) -> tuple[int, dict]:
    """为台账内项目生成 Profile 变更计划,不写目标项目。"""
    state = load_state(root)
    if project_str not in state.get("projects", {}):
        return 400, {"ok": False, "error": f"项目不在台账中,拒绝生成计划:{project_str}"}
    valid_profiles = {profile.name for profile in list_profiles(root)}
    if profile_name not in valid_profiles:
        return 400, {"ok": False, "error": f"Profile 不存在:{profile_name}"}
    try:
        plan = create_install_plan(
            root,
            root,  # Profile 计划从 registry 展开 source,不读取这个占位路径。
            Path(project_str),
            scope="profile",
            profile_name=profile_name,
        )
    except SystemExit as exc:
        return 400, {"ok": False, "error": str(exc)}
    return 200, {"ok": True, "plan": asdict(plan)}


def apply_profile_plan(root: Path, plan_id: str) -> tuple[int, dict]:
    """应用 Web 刚刚预览过的同一份 Profile plan。"""
    try:
        plan = load_install_plan(root, plan_id)
        if plan.scope != "profile":
            return 400, {"ok": False, "error": "Workbench 首期只执行 Profile 计划。"}
        if plan.project not in load_state(root).get("projects", {}):
            return 400, {"ok": False, "error": "计划目标项目已不在台账中。"}
        record = apply_install_plan(
            root,
            plan_id,
            approved=True,
            approval_source="workbench_confirm_install",
        )
    except SystemExit as exc:
        return 400, {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return 500, {"ok": False, "error": f"执行计划时发生意外错误:{exc}"}
    return 200, {
        "ok": True,
        "record": asdict(record),
        "message": "安装完成并验证",
        "undo_label": "撤销本次安装",
    }


def undo_record(root: Path, record_id: str) -> tuple[int, dict]:
    try:
        record = undo_change_record(root, record_id)
    except SystemExit as exc:
        return 400, {"ok": False, "error": str(exc)}
    return 200, {"ok": True, "record": asdict(record), "message": "已撤销本次安装"}


# ---------------------------------------------------------------------------
# HTTP 路由:前后端同源单端口
# ---------------------------------------------------------------------------


def make_handler(root: Path):
    """构造绑定了 hub root 的请求处理器类。"""

    class WorkbenchHandler(BaseHTTPRequestHandler):
        # 关掉默认的逐请求 stderr 日志,保持服务终端干净(出错时仍会有 traceback)
        def log_message(self, *args, **kwargs):  # noqa: D401
            pass

        def _send_json(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self) -> None:
            index = WEB_DIR / "index.html"
            if not index.is_file():
                self._send_json(500, {"ok": False, "error": "前端 index.html 缺失"})
                return
            body = index.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 —— http.server 约定大写
            if self.path in ("/", "/index.html"):
                self._send_html()
            elif self.path == "/api/state":
                self._send_json(200, build_state(root))
            elif self.path == "/api/records":
                self._send_json(200, {"records": [asdict(item) for item in list_change_records(root)]})
            else:
                self._send_json(404, {"ok": False, "error": f"未知路径: {self.path}"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path not in {"/api/apply", "/api/install-plan", "/api/apply-plan", "/api/undo"}:
                self._send_json(404, {"ok": False, "error": f"未知路径: {self.path}"})
                return
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                self._send_json(400, {"ok": False, "error": "请求体不是合法 JSON"})
                return
            if not isinstance(data, dict):
                self._send_json(400, {"ok": False, "error": "请求体必须是 JSON object"})
                return
            if self.path in {"/api/apply", "/api/install-plan"}:
                project = str(data.get("project") or "").strip()
                profile = str(data.get("profile") or "").strip()
                if not project or not profile:
                    self._send_json(400, {"ok": False, "error": "缺少 project 或 profile"})
                    return
                if self.path == "/api/apply":
                    status, payload = do_apply(root, project, profile)
                else:
                    status, payload = create_profile_plan(root, project, profile)
            elif self.path == "/api/apply-plan":
                plan_id = str(data.get("plan_id") or "").strip()
                if not plan_id:
                    self._send_json(400, {"ok": False, "error": "缺少 plan_id"})
                    return
                status, payload = apply_profile_plan(root, plan_id)
            else:
                record_id = str(data.get("record_id") or "").strip()
                if not record_id:
                    self._send_json(400, {"ok": False, "error": "缺少 record_id"})
                    return
                status, payload = undo_record(root, record_id)
            self._send_json(status, payload)

    return WorkbenchHandler


def serve(
    root: Path,
    host: str = "127.0.0.1",
    port: int = 4173,
    open_browser: bool = True,
    *,
    project: Path | None = None,
    practice: bool = False,
) -> None:
    """启动本地工作台。默认仅监听 127.0.0.1(本机),Ctrl-C 优雅退出。"""
    from .studio import handler

    if host not in ("127.0.0.1","localhost"):
        raise ValueError("请使用本机地址。")
    if not 0 <= port <= 65535:
        raise SystemExit("端口应在 0 到 65535 之间，可使用 --port 0 自动选择空闲端口。")
    try:
        httpd = ThreadingHTTPServer((host, port), handler(root, project, practice))
    except OSError as exc:
        raise SystemExit(
            f"无法监听本机端口 {port}。若端口被占用，请在原命令后加 --port 0 重试。"
        ) from exc
    url = f"http://{host}:{httpd.server_port}"
    print(f"skillhub 工作台已启动: {url}")
    print(f"  hub 根目录: {root}")
    print("  按 Ctrl-C 退出")
    if open_browser:
        # 延迟一点点再开浏览器,确保 server 已 ready(用线程避免阻塞)
        threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在退出工作台...")
    finally:
        httpd.shutdown()
        httpd.server_close()
