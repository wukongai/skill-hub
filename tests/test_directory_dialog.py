"""Directory actions and individual distribution in a disposable home."""

import shutil
import subprocess
from types import SimpleNamespace

import pytest

from skillhub import studio
from test_locations import do, get_row, linked, observe
from test_locations import lab as lab


def test_folder_only_current_catalog(lab, monkeypatch):
    root, _, source = lab
    item = get_row(root, source)
    called = []
    monkeypatch.setattr("subprocess.run", lambda argv, **kw: called.append(argv))
    monkeypatch.setattr(studio, "PLATFORM", "darwin", raising=False)
    do(root, "open-folder", item=item["id"])
    assert called == [["/usr/bin/open", "-a", "Finder", str(source)]]
    for body in [
        {"path": str(root)},
        {"item": "gone"},
        {"item": item["id"], "path": str(root)},
    ]:
        with pytest.raises(ValueError):
            do(root, "open-folder", **body)
    moved = source.rename(source.with_name("relocated"))
    with pytest.raises(ValueError):
        do(root, "open-folder", item=item["id"])
    source.symlink_to(moved)
    with pytest.raises(ValueError):
        do(root, "open-folder", item=item["id"])
    assert len(called) == 1
    observe("FOLDER", opened=len(called), forged=False, missing=False)


def test_links_group_without_repeating_directory(lab):
    root, project, source = lab
    for base, agent in [
        (root.parent, ".agents"),
        (root.parent, ".codex"),
        (project, ".agents"),
        (project, ".claude"),
    ]:
        linked(base, agent, source)
    row = get_row(root, source)
    groups = row.get("link_groups", [])
    assert [len(g["positions"]) for g in groups] == [2, 1, 1]
    assert [g["agent"] for g in groups] == ["codex", "codex", "claude-code"]
    assert {i for g in groups for i in g["positions"]} == set(range(4))
    assert {row["entries"][i]["target"] for g in groups for i in g["positions"]} == {
        str(source)
    }
    js = (studio.WEB / "studio.js").read_text()
    details = js[js.index("function inspectPaths") : js.index("function versionShortcut")]
    assert details.count("sourcePanel(s)") == 1 and "link_groups" in details
    assert "原文件目录" in js and "打开目录" in js
    assert "安装入口" not in js and "软链接保存的目标" not in js
    assert "open-folder" in js and "target-status" in js
    observe(
        "LINKS",
        links=len(row["entries"]),
        globalAgents=sum(not g["project"] for g in groups),
        projectAgents=sum(bool(g["project"]) for g in groups),
        sourceCards=details.count("sourcePanel(s)"),
    )


def test_installation_groups_by_full_project_path():
    js = (studio.WEB / "studio.js").read_text()
    assert "function installationGroups(" in js
    assert "function projectInstallations(" in js
    assert "查看项目安装" in js and "仅查看" in js
    if not shutil.which("node"):
        pytest.skip("Node.js is needed to run the browser grouping functions")
    functions = js[js.index("const where =") : js.index("function copyPath(")]
    checks = """
const assert = require("node:assert/strict");
const one = "/work/a/demo", two = "/work/b/demo";
const entry = (project, agent = "codex", kind = "symlink") => ({
  project, scope: project ? "project" : "global", agent, kind
});
const mixed = {entries: [entry(""), entry(""), entry(one),
                          entry(one, "claude-code"), entry(two)]};
const local = {entries: [entry(two, "codex", "directory")]};
const none = {entries: []};
assert.equal(where(mixed), "both");
assert.equal(where({entries: [entry("")]}), "global");
assert.equal(where(local), "project");
assert.equal(where(none), "none");
const groups = installationGroups(mixed);
assert.equal(groups.size, 3);
assert.equal(groups.get("").get("codex").length, 2);
assert.deepEqual([...groups.get(one).keys()], ["codex", "claude-code"]);
assert.equal(groups.get(two).size, 1);
assert.deepEqual([...installationGroups(mixed, two).keys()], ["", two]);
const projects = projectInstallations([mixed, local, none]);
assert.equal(projects.size, 2);
assert.equal(projects.get(one).items.length, 1);
assert.equal(projects.get(one).paths, 2);
assert.equal(projects.get(two).items.length, 2);
assert.equal(projects.get(two).paths, 2);
assert.deepEqual([...projects.get(two).agents], ["codex"]);
"""
    subprocess.run(["node", "-"], input=functions + checks, text=True, check=True)


def test_project_page_uses_same_scopes_as_library():
    js = (studio.WEB / "studio.js").read_text()
    assert "function projectFolders(" in js and "function matchesScope(" in js
    if not shutil.which("node"):
        pytest.skip("Browser checks require Node.js")
    functions = js[js.index("const where =") : js.index("function copyPath(")]
    checks = """
const assert = require("node:assert/strict");
const one = "/work/one/demo", two = "/work/two/demo", old = "/work/missing";
const entry = (project, agent = "codex") => ({
  project, scope: project ? "project" : "global", agent, kind: "symlink",
});
const mixed = { entries: [entry(""),entry(""),entry(one,"claude-code")] };
const globalOnly = {entries:[entry("")]};
const projectOnly = {entries:[entry(one)]};
const items = [mixed, globalOnly, projectOnly, {entries:[]}];
const data = {
  projects:[{name:"demo",path:two}],inactive_projects:[{path:old}],
  catalog:{items,home:"/home",coverage:[
    {project:"",status:"ok"},{project:one,status:"ok"},
    {project:one,status:"ok"},{project:two,status:"absent"},
    {project:old,status:"unavailable"}
  ]}
};
const visible=projectFolders(data);
assert.equal(visible.size,2);
assert.equal(visible.get(one).installed.items.length,2);
assert.equal(visible.get(one).installed.paths,2);
assert.equal(visible.get(one).managed,null);
assert.equal(visible.get(two).managed.path,two);
assert.equal(visible.get(two).installed.items.length,0);
assert.equal(visible.has(old),false);
assert.deepEqual(items.filter(s=>matchesScope(s,"project")),[mixed,projectOnly]);
assert.deepEqual(items.filter(s=>matchesScope(s,"global")),[mixed,globalOnly]);
assert.deepEqual(items.filter(s=>matchesScope(s,"both")),[mixed]);
assert.equal(matchesScope(mixed,"project",{agent:"codex"}),false);
assert.equal(matchesScope(mixed,"global",{agent:"claude-code"}),false);
assert.equal(projectFolders({...data,projects:[],catalog:{items:[globalOnly],coverage:[]}}).size,0);
"""
    subprocess.run(["node", "-"], input=functions + checks, text=True, check=True)


def test_installation_summary_keeps_downloads_and_empty_folders_out():
    js = (studio.WEB / "studio.js").read_text()
    assert "function installationSummary(" in js
    if not shutil.which("node"):
        pytest.skip("Browser checks require Node.js")
    functions = js[js.index("const where =") : js.index("function copyPath(")]
    checks = """
const assert = require("node:assert/strict");
const one = "/a/demo", two = "/b/demo", empty = "/x/test";
const entry = (project, agent = "codex", path = "") => ({
  project, scope: project ? "project" : "global", agent, path,
});
const shared = {name:"both",origin:"github",available:true,entries:[
  entry("", "codex", "/x/global"),entry(""),entry(one,"claude-code","/a/demo/x"),entry(two)
]};
const standalone = {name:"single",origin:"unregistered",entries:[entry("","claude-code")]};
const local = {name:"app",entries:[entry(one)]};
const study = {name:"read",origin:"tencent",available:true,entries:[]};
const missing = {name:"missing",origin:"github",available:false,entries:[]};
const items = [shared, standalone, local, study, missing];
const data = {projects:[{path:empty}],inactive_projects:[],
 catalog:{items,home:"/home",coverage:[{project:one,status:"ok"}]}};
const view = installationSummary(data);
assert.equal(view.total,3);
assert.equal(view.both,1);
assert.deepEqual(view.globalItems,[shared,standalone]);
assert.equal(view.projectCount,2);
assert.deepEqual(view.installedFolders.map(x=>x.path),[one,two]);
assert.deepEqual(view.otherFolders.map(x=>x.path),[empty]);
assert.deepEqual(items.filter(s=>matchesScope(s,"installed")),[shared,standalone,local]);
assert.deepEqual(items.filter(s=>matchesScope(s,"none")),[study,missing]);
assert.deepEqual(items.filter(isDownload),[shared,study]);
assert.deepEqual(globalMatches(view.globalItems, "CODEx", ""),[shared]);
assert.deepEqual(globalMatches(view.globalItems, "single", "claude-code"),[standalone]);
assert.deepEqual(globalMatches(view.globalItems, "both", "claude-code"),[]);
assert.deepEqual(globalMatches(view.globalItems, "/a/demo", ""),[]);
assert.deepEqual(projectLabels([one, two, "/a/test"]),[one, two, "test"]);
const none = installationSummary({...data,catalog:{...data.catalog,items:[study]}});
assert.equal(none.total,0);
assert.equal(none.installedFolders.length,0);
assert.equal(none.otherFolders.length,2);
"""
    subprocess.run(["node", "-"], input=functions + checks, text=True, check=True)


def test_agent_and_project_filters_use_one_physical_path():
    js = (studio.WEB / "studio.js").read_text()
    assert "已安装项目" in js and "manual_agents" in js
    assert "function agentMatches(" in js
    if not shutil.which("node"):
        pytest.skip("Browser checks require Node.js")
    functions = js[js.index("const where =") : js.index("function copyPath(")]
    checks = """
const assert=require("node:assert/strict");
const x={name:"demo",entries:[
 {scope:"global",agent:"codex",shared:["antigravity","kimi-code"],path:"/u/.agents/skills/demo"},
 {scope:"project",project:"/p",agent:"codex",shared:["antigravity","kimi-code"]},
 {scope:"project",project:"/q",agent:"workbuddy"}]};
assert.ok(matchesScope(x,"project",{project:"/p",agent:"antigravity"}));
assert.ok(!matchesScope(x,"project",{project:"/p",agent:"workbuddy"}));
assert.ok(matchesScope(x,"project",{project:"/q",agent:"workbuddy"}));
assert.deepEqual(globalMatches([x],"","kimi-code"),[x]);
assert.deepEqual(globalMatches([x],"","workbuddy"),[]);
assert.ok(matchesScope(x,"project",{project:"/p",agent:"kimi-code"}));
assert.equal(projectInstallations([x]).get("/p").paths,1);
"""
    subprocess.run(["node", "-"], input=functions + checks, text=True, check=True)


def test_library_splits_filters_and_keeps_the_active_choices_visible():
    js = (studio.WEB / "studio.js").read_text()
    view = js[js.index("function libraryView()") : js.index("function bundlesView()")]
    assert "来源、安装与版本" not in view
    assert "筛选安装与版本" not in view
    assert "只看 Skill Hub 下载的" in view and "只看内容或版本有变化的" in view
    for label in ("更多筛选", "安装范围", "文件来源", "安装形式", "版本号", "排查条件"):
        assert label in view
    assert 'aria-expanded' in view and 'aria-controls' in view
    assert "清除筛选" in view
    assert "resetLibraryFilters(" in (studio.WEB / "discover.js").read_text()


def run_library_matchers(checks):
    if not shutil.which("node"):
        pytest.skip("Browser checks require Node.js")
    js = (studio.WEB / "studio.js").read_text()
    functions = js[js.index("const where =") : js.index("function copyPath(")]
    fixture = """
const assert=require("node:assert/strict");
const agent=x=>x,methodName=e=>e.method;
const s={key:"study",keys:["study"],name:"note",source:"/src/study",available:true,origin:"github",
  version:{value:"1.2",change:"content"},entries:[
   {scope:"global",agent:"codex",kind:"directory",method:"unknown",path:"/global/example"},
   {scope:"project",project:"/p",agent:"codex",shared:["antigravity"],kind:"symlink",method:"hub",path:"/p/link"},
   {scope:"project",project:"/q",agent:"workbuddy",kind:"symlink",method:"skills-lock",path:"/q/other"}]};
"""
    subprocess.run(["node", "-"], input=functions + fixture + checks, text=True, check=True)


def test_library_filters_intersect_on_one_installation_and_keep_downloads_separate():
    run_library_matchers("""
const f={downloaded:true,range:"both",project:"/p",agent:"antigravity",kind:"symlink",
  method:"hub",registry:"known",version:"declared",changed:true};
assert.ok(libraryMatches(s,f));
assert.ok(libraryMatches(s,{...f,project:"*",q:"/P/link"}));
for (const conflict of [{origin:"tencent"},{range:"global"},{version:"missing"},{agent:"workbuddy"},
  {kind:"directory"},{method:"skills-lock"},{registry:"found"},{project:"/q"},{q:"/q/other"}])
  assert.ok(!libraryMatches(s,{...f,...conflict}),JSON.stringify(conflict));
const download={...s,entries:[],version:{value:null,change:"unknown"}};
assert.ok(libraryMatches(download,{downloaded:true,version:"missing"}));
assert.ok(!libraryMatches({...download,origin:"local"},{downloaded:true}));
assert.ok(libraryMatches(download,{origin:"github",downloaded:true}));
assert.ok(!libraryMatches(download,{origin:"tencent",downloaded:true}));
assert.ok(!libraryMatches(download,{changed:true}));
assert.ok(!libraryMatches(download,{kind:"directory"}));
assert.ok(!libraryMatches({...download,available:false},{downloaded:true}));
assert.ok(libraryMatches({...download,origin:"tencent"},{origin:"tencent"}));
assert.ok(libraryMatches({...download,origin:"local"},{origin:"local"}));
assert.ok(libraryMatches({...download,key:null,origin:"unregistered"},{origin:"unregistered",registry:"found"}));
assert.ok(libraryMatches({...s,origin:"plugin",version:{change:"version"}},{origin:"plugin",changed:true}));
assert.ok(!libraryMatches({...s,version:{value:"1.2",change:"same"}},f));
assert.ok(!libraryMatches(s,{method:"hub",kind:"directory"}));
assert.ok(libraryMatches(s,{project:"/q",kind:"symlink",method:"skills-lock"}));
assert.ok(libraryMatches(s,{range:"global",agent:"codex"})===false);
assert.ok(libraryMatches({...s,entries:[s.entries[0]]},{range:"global",agent:"codex"}));
assert.ok(libraryMatches({...s,entries:[s.entries[1]]},{range:"project",agent:"codex"}));
""")


def test_library_transitions_clear_only_incompatible_filters_and_reset_paging():
    run_library_matchers("""
const f=libraryDefaults();
Object.assign(f,{origin:"github",changed:true,registry:"known",version:"declared",
  method:"hub",kind:"symlink",project:"/p",agent:"codex",range:"both",page:3,q:"word"});
changeLibraryFilter(f,"scope","none");
assert.deepEqual(f,{...libraryDefaults(),scope:"none",origin:"github",changed:true,
    registry:"known",version:"declared",q:"word"});
changeLibraryFilter(f,"kind","directory");
assert.equal(f.scope,"installed");
changeLibraryFilter(f,"project","/p");
changeLibraryFilter(f,"range","global");
assert.equal(f.project,"");
changeLibraryFilter(f,"project","*");
assert.equal(f.range,"");
assert.equal(f.kind,"directory");
changeLibraryFilter(f,"version","");
assert.equal(f.changed,true);
assert.equal(f.origin,"github");
assert.equal(f.version,"");
changeLibraryFilter(f,"downloaded",true);
assert.equal(f.origin,"github");
changeLibraryFilter(f,"origin","local");
assert.equal(f.downloaded,false);
changeLibraryFilter(f,"downloaded",true);
assert.equal(f.origin,"");
assert.equal(f.downloaded,true);
const all=libraryDefaults();
changeLibraryFilter(all,"range","project");
changeLibraryFilter(all,"range","");
assert.deepEqual(all,libraryDefaults());
assert.equal(f.page,0);
""")


def test_installation_check_groups_missing_project_directories():
    if not shutil.which("node"):
        pytest.skip("Browser checks require Node.js")
    js = (studio.WEB / "studio.js").read_text()
    functions = js[
        js.index("function installationIssues(") : js.index("function libraryReport(")
    ]
    checks = """
const assert = require("node:assert/strict");
const agent = x => x, shortName = path => path.split("/").pop();
const dead = "/work/old";
const unavailable = (project,agent) => ({
  project,agent,status:"unavailable",folder:project+"/"+agent+"/skills"
});
const catalog = {
  issues:[], items:[], collisions:[], observation_warnings:[],
  coverage:[unavailable(dead,"codex"),unavailable(dead,"claude-code"),
            unavailable(dead+"-active","codex"),unavailable("","claude-code")],
};
const data = {catalog, inactive_projects: [{name:"old",path:dead}]};
const issues = installationIssues(data);
assert.deepEqual(issues.map(x=>x.path),[dead,"/work/old-active/codex/skills","/claude-code/skills"]);
assert.equal(issues[1].detail,"项目安装 · old-active");
assert.equal(issues[2].detail,"全局安装");
assert.equal(catalog.coverage.length,4);
"""
    subprocess.run(["node", "-"], input=functions + checks, text=True, check=True)


def test_add_and_preview_do_not_install(lab):
    root, _, _ = lab
    home = root.parent
    source = home / "source" / "new-skill"
    source.mkdir()
    (source / "SKILL.md").write_text("# Example")
    original = linked(home, ".codex", source, source.name)
    target = home / "empty-project"
    target.mkdir()
    before = (root / "state.yaml").read_bytes()
    added = do(root, "local", source=str(source))["item"]
    assert (root / "state.yaml").read_bytes() == before
    assert [e["path"] for e in get_row(root, source)["entries"]] == [str(original)]
    do(root, "project", project=str(target))
    assert not list(target.iterdir())
    plan = do(
        root,
        "single-plan",
        key=added["key"],
        project=str(target),
        scope="project",
        agents=["codex"],
    )["plan"]
    assert plan["actions"][0]["action"] == "create"
    assert not list(target.iterdir())
    assert not (home / ".agents/skills" / source.name).exists()
    assert original.is_symlink() and original.resolve() == source


def test_target_status_is_read_only(lab):
    root, project, source = lab
    empty = root.parent / "另一个工作文件夹"
    empty.mkdir()
    linked(project, ".agents", source)
    taken = project / ".claude/skills/notes"
    taken.mkdir(parents=True)
    (taken / "SKILL.md").write_text("# keep")
    args = dict(scope="project", key="notes")
    before = (root / "state.yaml").read_bytes()
    known = do(root, "target-status", **args, project=str(project))
    assert known["associated"] and known["targets"]["codex"]["status"] == "linked"
    assert known["targets"]["claude-code"]["status"] == "conflict"
    new = do(root, "target-status", **args, project=str(empty))
    assert not new["associated"] and not list(empty.iterdir())
    assert new["targets"]["codex"] == {
        "status": "create",
        "path": str(empty / ".agents/skills/notes"),
    }
    assert before == (root / "state.yaml").read_bytes()
    with pytest.raises(ValueError):
        do(root, "target-status", **args, project=str(root))
    with pytest.raises(ValueError):
        do(root, "target-status", **args, project=str(root.parent))
    with pytest.raises(ValueError):
        studio.manage(root, "target-status", dict(key="notes", scope="global"), True)
    orig = root.parent / ".agents/skills/direct"
    orig.mkdir(parents=True)
    (orig / "SKILL.md").write_text("# Original")
    from skillhub import library

    library.register(root, orig)
    own = do(root, "target-status", scope="global", key="direct")
    assert own["targets"]["codex"]["status"] == "original"
    assert not get_row(root, orig)["link_groups"]
    observe(
        "TARGET",
        existing=known["targets"]["codex"]["status"],
        physical=own["targets"]["codex"]["status"],
        free=new["targets"]["codex"]["status"],
        blocked=known["targets"]["claude-code"]["status"],
        noWrites=not list(empty.iterdir()),
    )


def test_target_native_picker_and_cancel(lab, monkeypatch):
    root, project, _ = lab
    monkeypatch.setattr(studio, "PLATFORM", "darwin", raising=False)

    def picker(argv, **kw):
        assert argv[:2] == ["/usr/bin/osascript", "-e"]
        return SimpleNamespace(returncode=0, stdout=str(project) + "\n")

    monkeypatch.setattr("subprocess.run", picker)
    assert do(root, "pick-project")["project"] == str(project)
    monkeypatch.setattr(
        "subprocess.run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="\n")
    )
    assert do(root, "pick-project")["project"] is None
    with pytest.raises(ValueError):
        studio.manage(root, "pick-project", {}, True)
    with pytest.raises(ValueError):
        do(root, "pick-project", project=str(root))


def test_folder_http_rejects_foreign_and_read_only(lab, monkeypatch):
    from test_learner import client
    from skillhub.inspector_http import handler_for

    root, project, source = lab
    data = {"item": get_row(root, source)["id"]}
    opened = []
    monkeypatch.setattr("subprocess.run", lambda *a, **k: opened.append(a))
    monkeypatch.setattr(studio, "PLATFORM", "darwin", raising=False)
    with client(studio.handler(root, project)) as call:
        call("/api/open-folder", data, origin="https://example.invalid", code=403)
        call("/api/open-folder", {"item": "unknown"}, code=400)
        call("/api/open-folder", data)
    with client(handler_for(root, project)) as call:
        call("/api/open-folder", data, code=404)
    assert len(opened) == 1


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))


def test_my_skills_counts_each_source_once_regardless_of_origin():
    run_library_matchers("""
const uninstalled={...s, entries:[]};
const cn={...uninstalled,origin:"tencent"};
const local={...uninstalled,origin:"local"};
const missing={...uninstalled,available:false};
const found={...s,origin:"unregistered",entries:[s.entries[1]]};
const groups=skillGroups([local,s,uninstalled,cn,found,missing]);
assert.deepEqual(groups.installed,[s,found]);
assert.deepEqual(groups.waiting,[local,uninstalled,cn,missing]);
assert.deepEqual(groups.waiting.filter(isDownload),[uninstalled,cn]);
assert.deepEqual(skillGroups([]),{installed:[],waiting:[]});
assert.equal(skillGroups([{...cn,entries:[s.entries[0]]}]).waiting.length,0);
assert.deepEqual(skillGroups([{...s,entries:[]}]).waiting,[uninstalled]);
const originals=Array.from({length:43},(_,i)=>({...local,id:String(i)}));
assert.equal(skillGroups(originals).waiting.length,43);
assert.equal(skillGroups([...originals,cn,s]).waiting.length,44);
""")


def test_my_skills_routes_support_existing_links_and_initial_view():
    run_library_matchers("""
const mixed=skillGroups([s,{...s,entries:[]}]);
const empty=skillGroups([]);
const waiting=skillGroups([{...s,entries:[]}]);
assert.equal(skillView("#library",mixed),"installed");
assert.equal(skillView("#library",waiting),"none");
assert.equal(skillView("#library",empty),"none");
assert.equal(skillView("#downloads",mixed),"none");
assert.equal(skillView("#installed",waiting),"installed");
assert.equal(skillView("#installs",waiting),"global");
assert.equal(skillView("#projects",empty),"project");
""")


def test_alert_counts_keep_overlap_security_and_broken_links_separate():
    if not shutil.which("node"):
        pytest.skip("Node.js runs browser summaries")
    js = (studio.WEB / "studio.js").read_text()
    parts = js[
        js.index("function installationIssues(") : js.index("function libraryReport(")
    ]
    alerts = (studio.WEB / "alerts.js").read_text()
    test = """
const assert=require("node:assert/strict"), agent=x=>x, shortName=x=>x;
const sample={catalog:{items:[],issues:[],coverage:[],collisions:[],observation_warnings:[]},inactive_projects:[],security_checks:{}};
const overlap={scope:"project",overlap:{reason:"check"},kind:"symlink"};
for(let i=0;i<6;i++)sample.catalog.items.push({id:String(i),version:{digest:"v"},available:true,entries:i?[]:[overlap,overlap]});
sample.catalog.issues.push({status:"invalid",name:"one"},{status:"broken",name:"two"},{status:"unreadable",name:"three"});
sample.catalog.collisions.push({name:"notes",sources:["/a","/b"]});
let model=alertModel(sample);
assert.equal(model.overlap.length,1);
assert.equal(model.links,2);
assert.equal(model.groups.broken.length,1);
assert.equal(model.groups.invalid.length,1);
assert.equal(model.groups.unreadable.length,1);
assert.equal(model.groups.collision.length,1);
assert.equal(model.health.unchecked.length,6);
assert.equal(model.health.checked,0);
sample.security_checks=Object.fromEntries(["blocked","review","clear","failed","clear"].map((status,i)=>[String(i),{status,version:"v",partial:i===2}]));
sample.security_checks["5"]={version:"outdated",status:"blocked"};
model=alertModel(sample);
assert.equal(model.health.blocked.length,1);
assert.equal(model.health.review.length,1);
assert.equal(model.health.checked,4);
assert.equal(model.health.failed.length,1);
assert.equal(model.health.unchecked.length,1);
assert.equal(model.health.partial,1);
assert.ok(alertCards(model,false).find(c=>c.key==="security").sub.includes("已查 4/6"));
assert.equal(alertCards(model,true).some(c=>c.key==="security"),false);
"""
    subprocess.run(
        ["node", "-"], input=parts + alerts + "\n" + test, check=True, text=True
    )


def test_alert_guidance_separates_empty_nested_assets_and_broken_links():
    if not shutil.which("node"):
        pytest.skip("Node.js runs browser summaries")
    script = (studio.WEB / "alerts.js").read_text()
    checks = """
const assert = require("node:assert/strict");
const missing = (missing, extra={}) => alertAdvice({status:"invalid",missing,...extra}).join(" ");
assert.match(missing("empty"), /空目录.*完整.*SKILL.md/);
assert.match(missing("contents"), /备份.*补回 SKILL.md/);
assert.match(missing("nested",{child:"actual"}), /子目录.*actual/);
assert.match(missing("type"), /普通文件/);
assert.match(missing("unknown"), /访问权限/);
assert.match(missing("contents",{link:"../src"}), /软链接指向/);
assert.match(alertAdvice({status:"invalid",missing:"contents"},3)[1], /3 个安装位置共用/);
assert.match(alertAdvice({status:"broken",main_link:true})[0], /SKILL.md/);
assert.match(alertAdvice({status:"broken"})[0], /安装软链接/);
assert.equal(alertAdvice({status:"unreadable"}), null);
"""
    subprocess.run(["node", "-"], input=script + checks, text=True, check=True)


def test_alert_folder_http_is_local_only(lab, monkeypatch):
    from test_learner import client
    from skillhub.inspector_http import handler_for

    root, project, _ = lab
    path = project / ".agents/skills/empty"
    path.mkdir(parents=True)
    opened = []
    monkeypatch.setattr(
        studio,
        "open_directory",
        lambda target: opened.append(target) or {"opened": True},
    )
    with client(studio.handler(root, project)) as call:
        selected = call("/api/state")["alert_folders"][str(path)]
        data = {"id": selected["id"]}
        call("/api/open-alert-folder", data, origin="https://example.invalid", code=403)
        call("/api/open-alert-folder", {"id": "unknown"}, code=400)
        call("/api/open-alert-folder", {**data, "path": str(path)}, code=400)
        assert call("/api/open-alert-folder", data)["opened"]
    with client(handler_for(root, project)) as call:
        call("/api/open-alert-folder", data, code=404)
    assert opened == [path]


def test_alert_strategies_cover_every_check_and_classify_limited_results():
    if not shutil.which("node"):
        pytest.skip("Node.js runs browser summaries")
    script = (studio.WEB / "alerts.js").read_text()
    checks = """
const assert = require("node:assert/strict");
const fake = {catalog:{items:[]}};
const model = alertModel(fake, Object.keys(alertKinds).map(code=>({code})));
for (const card of alertCards(model,false)) {
  assert.ok(card.action,card.key);
  if (card.key !== "security") assert.ok(card.reason && card.next && card.verify,card.key);
}
const empty = alertModel(fake,[]);
for(const c of alertCards(empty,false)) {
  if (c.key !== "security") assert.equal(c.action,"无需处理");
}
const states=["blocked","review","unchecked","failed","clear"];
for(const key of states) {
 const h = securityAdvice(key,true,false);
 assert.ok(h.next && h.verify && h.action && h.reason);
}
assert.match(securityAdvice("blocked",true,false).next,/暂停使用/);
assert.match(securityAdvice("review",true,false).next,/权限/);
assert.match(securityAdvice("unchecked",false,false).next,/请 Agent 体检/);
assert.match(securityAdvice("failed",true,false).next,/重试体检/);
assert.match(securityAdvice("clear",true,true).next,/未覆盖/);
assert.notEqual(securityAdvice("clear",true,true).action,securityAdvice("clear",true,false).action);
const d = digest => ({version:{digest}});
assert.match(compareSources([d("abc"),d("abc")]),/已检查文件相同/);
assert.match(compareSources([d("abc"),d("def")]),/已检查文件不同/);
assert.match(compareSources([d(null),d("def")]),/无法比较/);
assert.match(compareSources([d("abc"),undefined]),/无法比较/);
const sample={catalog:{items:[{available:true,id:"a",entries:[],version:{digest:"v"}}]}};
const security = () => alertCards(alertModel(sample,[]),false).find(c=>c.key==="security");
assert.equal(security().value,"未体检");
assert.equal(security().summary,"未体检");
sample.security_checks={a:{status:"clear",version:"v"}};
assert.equal(security().summary,"0");
sample.catalog.items.push({...sample.catalog.items[0],id:"b"});
assert.equal(security().summary,"未查全");
sample.catalog.items.pop();
sample.security_checks={a:{status:"clear",version:"v",partial:true}};
assert.match(security().action,/未覆盖/);
assert.equal(security().summary,"未查全");
assert.equal(security().status,"warn");
sample.security_checks.a={status:"review",version:"v"};
assert.match(security().action,/复查/);
assert.equal(security().summary,"需复查");
sample.security_checks.a={status:"blocked",version:"v"};
assert.match(security().action,/暂停|暂缓/);
assert.equal(security().summary,"1");
sample.security_checks.a={status:"failed",version:"v"};
assert.match(security().action,/重试/);
assert.equal(security().summary,"未完成");
sample.security_checks.a.version="stale";
assert.equal(security().value,"未体检");
"""
    subprocess.run(["node", "-"], input=script + checks, text=True, check=True)


def test_close_stays_clickable_after_scrolling_alerts(lab):
    """Optional real-browser check against the same workbench as the learner."""
    from http.server import ThreadingHTTPServer
    from pathlib import Path
    from threading import Thread

    browser_api = pytest.importorskip("playwright.sync_api")
    root, project, source = lab
    linked(project, ".agents", source)
    for n in range(12):
        (project / ".agents/skills" / f"missing-{n}").mkdir()
    with browser_api.sync_playwright() as pw:
        choices = [
            pw.chromium.executable_path,
            shutil.which("chromium"),
            shutil.which("google-chrome"),
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        ]
        exe = next((p for p in choices if p and Path(p).is_file()), None)
        if not exe:
            pytest.skip("Chromium is required for the scroll test")
        browser = pw.chromium.launch(executable_path=exe, headless=True)
        with ThreadingHTTPServer(
            ("127.0.0.1", 0), studio.handler(root, project)
        ) as http:
            Thread(target=http.serve_forever, daemon=True).start()
            try:
                page = browser.new_page()
                page.set_default_timeout(8000)
                page.goto(f"http://127.0.0.1:{http.server_port}/#installed")
                dialog = page.locator("#modal")
                close = page.locator("#close")
                for width, height in [(1360, 820), (390, 770), (320, 560), (640, 320)]:
                    page.set_viewport_size(dict(width=width, height=height))
                    bar = page.locator(".libraryAlerts")
                    bar.wait_for()
                    assert bar.locator(".alertChip small").count() == 0
                    assert "检查 SKILL.md" not in bar.inner_text()
                    chip = bar.locator(".alertChip").filter(has_text="缺主文件")
                    assert chip.locator("strong").inner_text() == "12"
                    assert bar.locator(".alertChip").evaluate_all(
                        """chips => chips.every(c => c.scrollWidth <= c.clientWidth &&
                        Math.abs(c.firstChild.getBoundingClientRect().y -
                            c.lastChild.getBoundingClientRect().y) < 2)"""
                    )
                    chip.press("Enter")
                    dialog.locator(".alertRow").first.wait_for()
                    selected = dialog.locator(".alertTile[aria-pressed=true]")
                    assert "缺少主文件" in selected.inner_text()
                    assert "检查 SKILL.md" in selected.inner_text()
                    assert "12 处" in dialog.locator(".alertTitle").inner_text()
                    assert "如何确认" in dialog.locator(".checkGuide").inner_text()
                    initial = close.bounding_box()
                    for fraction in (0.5, 1):
                        dialog.evaluate(
                            "(el, f) => el.scrollTop = (el.scrollHeight - el.clientHeight) * f",
                            fraction,
                        )
                        assert dialog.evaluate("el => el.scrollTop > 0")
                        current = close.bounding_box()
                        assert abs(current["y"] - initial["y"]) < 1
                        assert abs(current["x"] - initial["x"]) < 1
                    # Click the original position without Playwright scrolling the button into view.
                    page.mouse.click(
                        initial["x"] + initial["width"] / 2,
                        initial["y"] + initial["height"] / 2,
                    )
                    assert not dialog.is_visible()
            finally:
                http.shutdown()
                browser.close()


def test_overview_is_a_local_workbench(lab, monkeypatch):
    """The page must resolve an actual source before offering its actions."""
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from pathlib import Path

    browser_api = pytest.importorskip("playwright.sync_api")
    root, project, source = lab
    monkeypatch.delenv("SKILLHUB_ENGINEERING_CLI", raising=False)
    linked(project, ".agents", source)
    other = root.parent / ".claude/skills/notes"
    other.mkdir(parents=True)
    (other / "SKILL.md").write_text("# Second note")
    with browser_api.sync_playwright() as pw:
        exe = next((p for p in (
            pw.chromium.executable_path, shutil.which("chromium"),
            shutil.which("google-chrome"),
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        ) if p and Path(p).is_file()), None)
        if not exe:
            pytest.skip("Chromium is required for the navigation test")
        browser = pw.chromium.launch(executable_path=exe, headless=True)
        with ThreadingHTTPServer(
            ("127.0.0.1", 0), studio.handler(root, project)
        ) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                page = browser.new_page()
                page.set_default_timeout(6000)
                reads = []
                page.on("request", lambda r: reads.append((r.method, r.url)))
                page.goto(origin)
                page.wait_for_selector("nav a[aria-current]")
                assert page.locator("nav a[aria-current]").inner_text() == "概览"
                matched = page.locator(".homeChoice")
                assert matched.count() == 2
                first = matched.first
                first.press("ArrowDown")
                assert matched.last.get_attribute("aria-pressed") == "true"
                matched.last.press("ArrowUp")
                assert first.get_attribute("aria-pressed") == "true"
                search = page.get_by_role("searchbox", name="搜索本机 Skill")
                search.fill("  .CLAUDE/skills  ")
                assert matched.count() == 1
                detail = page.locator(".homeSelected")
                assert ".claude/skills/notes" in detail.inner_text()
                search.fill("no-such-source")
                assert not detail.locator("button").count()
                page.get_by_role("button", name="清除搜索").click()
                matched.filter(has_text=".claude/skills").click()
                assert all(m == "GET" and u.startswith(origin + "/") for m, u in reads)
                detail.get_by_role("button", name="查看与学习").click()
                page.get_by_text("# Second note", exact=False).first.wait_for()
                page.keyboard.press("Escape")
                detail.get_by_role("button", name="安装管理").click()
                assert ".claude/skills/notes" in page.locator(".managerSource").inner_text()
                page.keyboard.press("Escape")
                detail.get_by_role("button", name="健康体检").click()
                assert str(other) in page.locator(".healthHandoff").inner_text()
                page.keyboard.press("Escape")
                for w in (1360, 768, 390, 320):
                    page.set_viewport_size({"width": w, "height": 740})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.goto(origin + "/#installed")
                page.locator(".locTable").wait_for()
                page.reload()
                page.locator(".locTable").wait_for()
                assert page.locator("nav a[aria-current]").inner_text() == "我的技能"
                page.goto(origin + "/#other")
                search.wait_for()
            finally:
                server.shutdown()
                browser.close()
