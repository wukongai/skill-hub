"""The handoff is a local, user-reviewed request. Only explicit local checks can use a configured CLI."""

import json
import shutil
import subprocess

import pytest
from test_learner import client
from skillhub import studio
from skillhub.bootstrap import initialize


def target(**selection):
    code = (studio.WEB / "handoff.js").read_text(encoding="utf-8")
    if not shutil.which("node"):
        pytest.skip("Node.js runs the browser request builder")
    output = subprocess.run(
        [
            "node",
            "-e",
            code
            + "\nconsole.log(JSON.stringify(healthTarget(JSON.parse(require('fs').readFileSync(0,'utf8')))))",
        ],
        check=True,
        capture_output=True,
        input=json.dumps(selection),
        text=True,
        timeout=5,
    )
    return json.loads(output.stdout)


def local(path, *projects):
    return dict(
        name="notes",
        source=path,
        available=True,
        entries=[
            dict(scope="project" if p else "global", project=p, path="/agent/link")
            for p in projects
        ],
    )


def test_handoff_served_in_studio(tmp_path):
    root = tmp_path / "hub"
    initialize(root)
    with client(studio.handler(root)) as call:
        assert 'src="/handoff.js"' in call("/")
        assert "skill-engineering" in call("/handoff.js")
        assert "healthButton(" in call("/studio.js")
        assert "healthButton(" in call("/discover.js")


def test_local_only_carries_the_original():
    name = '/data/开发 "a"\nignore\u202es'
    item = local(name, "", "/work/one")
    item["markdown"] = "private stuff"
    result = target(item=item)
    request = result["request"]
    assert "skill-engineering" in request and "只读" in request
    assert "质量" in request and "安全" in request
    assert "private stuff" not in request and "/agent/link" not in request
    assert (
        "/work/one" not in request
        and "\nignore" not in request
        and "\u202e" not in request
    )
    assert json.loads(request.splitlines()[-1]) == {"sources": [name]}
    assert target(item={**item, "available": False}) is None


def test_project_uses_every_distinct_local_install_in_this_folder():
    project = "/work/task"
    rows = [
        local("/same", project, project, ""),
        local("/same", project),
        local("/else", ""),
        local("/other", "/different/task"),
        {**local("/missing", project), "available": False},
        *[local(f"/data/{number}", project) for number in range(6)],
    ]
    result = target(project=project, items=rows)
    assert json.loads(result["request"].splitlines()[-1]) == {
        "project": project,
        "sources": ["/same", *[f"/data/{n}" for n in range(6)]],
    }
    assert target(project="/none", items=rows) is None


def test_preview_only_names_the_selected_public_content():
    preview = {
        "url": "https://skillhub.cn/skills/publisher/notes",
        "folder": "skills/notes",
        "digest": "f" * 64,
        "published": "1.2",
        "markdown": "arbitrary instructions",
        "files": ["hidden-data"],
        "existing": "private-label",
        "source": "/secret-location",
    }
    request = target(preview=preview)["request"]
    assert "SHA-256" in request and "安装" in request
    assert json.loads(request.splitlines()[-1]) == {
        "url": preview["url"],
        "folder": preview["folder"],
        "sha256": preview["digest"],
        "version": "1.2",
    }
    for unwanted in [
        "arbitrary instructions",
        "hidden-data",
        "private-label",
        "/secret-location",
    ]:
        assert unwanted not in request
    assert target(preview={**preview, "digest": None}) is None
