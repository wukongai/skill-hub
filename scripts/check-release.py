"""Check version agreement and the privacy boundary of distributable files."""

from pathlib import Path
import re
import sys
import zipfile
import subprocess

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from skillhub import __version__  # noqa: E402


def validate(name, data):
    if re.search(
        rb"(/[U]sers/[^/\s]+/|/[h]ome/[^/\s]+/|/[p]rivate/tmp/|[A-Za-z]:\\Users\\|-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})",
        data,
    ):
        raise SystemExit(f"Review local paths or sensitive content in {name}")
    if Path(name).name in {"state.yaml", ".env", "settings.local.json"} or (
        Path(name).name == "registry.yaml" and data.strip() != b"skills: {}"
    ):
        raise SystemExit(f"Unexpected user data: {name}")


def main():
    for name in ("README.md", "README.en.md", "CHANGELOG.md", "pyproject.toml"):
        if __version__ not in (root / name).read_text(encoding="utf-8"):
            raise SystemExit("Version mismatch: " + name)
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if set(rel.parts) & {
            ".git",
            ".venv",
            "__pycache__",
            ".pytest_cache",
            ".ruff_cache",
            "build",
            "dist",
        }:
            continue
        if path.is_symlink():
            raise SystemExit("Unexpected symlink: " + str(rel))
        if path.is_file():
            validate(str(rel), path.read_bytes())
    for whl in (root / "dist").glob("*.whl"):
        with zipfile.ZipFile(whl) as archive:
            for required in (
                "skillhub/defaults/registry.yaml",
                "skillhub/defaults/adapters/codex.yaml",
                "skillhub/web/personal.js",
                "skillhub/personal.py",
                "skillhub/fslinks.py",
                "skillhub/usage.py",
                "skillhub/usage_receiver.py",
                "skillhub/web/studio.js",
                "skillhub/web/studio.css",
                "skillhub/web/studio.html",
                "skillhub/studio.py",
                "skillhub/study.py",
                "skillhub/case_study.py",
                "skillhub/study_audit.py",
                "skillhub/web/study.js",
                "skillhub/web/alerts.js",
                "skillhub/locations.py",
                "skillhub/versions.py",
                "skillhub/library.py",
                "skillhub/github.py",
                "skillhub/discovery.py",
                "skillhub/camp.py",
                "skillhub/defaults/camp.json",
                "skillhub/web/discover.js",
                "skillhub/web/handoff.js",
                "skillhub/web/inspect.js",
                "skillhub/web/report.js",
                "skillhub/web/inspect.html",
                "skillhub/web/inspect.css",
            ):
                archive.getinfo(required)
            for item in archive.namelist():
                validate(item, archive.read(item))
    subprocess.run(
        [sys.executable, "-B", str(root / "scripts/classroom.py"), "--check"],
        check=True,
    )
    print("Release checks passed", __version__)


if __name__ == "__main__":
    main()
