"use strict";
const $ = id => document.getElementById(id);
const kinds = {assets:"独立资产",entries:"安装入口",issues:"待核对问题",plugins:"插件组件"};
const scopes = {global:"全局",project:"项目"};
const storeKey = "skillhub.inspector.history.v1";
let report, tab = "assets", saved = false, active = null;
const dialog = $("dialog"), body = $("body");
function el(tag,text,cls) {
  const out=document.createElement(tag);
  if(text != null) out.textContent=text;
  if(cls) out.className=cls;
  return out;
}
function button(label,fn,cls) {
  const out=el("button",label,cls);
  out.onclick=fn;
  return out;
}
function popup(title) {
  $("dialogTitle").textContent=title;
  body.replaceChildren();
  dialog.scrollTop=0;
  if (!dialog.open) dialog.showModal();
}
function notice(text){$("notice").textContent=text;}
function cancel() {
  if(active) {
    const job=active;
    active=null;
    fetch("/api/cancel",post({job})).catch(()=>{});
    notice("检测已取消，未替换已有报告。");
  }
  dialog.close();
}
$("close").onclick=cancel;
dialog.oncancel=cancel;
function post(data) {
  return {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)};
}
async function api(path,params) {
  const resp=await fetch("/api/"+path,params);
  const data=await resp.json();
  if(!resp.ok) throw new Error(data.error||"读取失败");
  return data;
}
async function choose() {
  popup("选择检测范围");
  try {
    const opts=await api("options");
    const checks=(label,items)=>{
      body.append(el("h3",label));
      return Object.entries(items).map(([value,text])=>{
        const row=el("label"),box=el("input");
        box.type="checkbox"; box.value=value; box.checked=true;
        row.append(box,el("span",text)); body.append(row);
        return box;
      });
    };
    const roots=checks("目录",Object.fromEntries(Object.entries(opts.roots).map(([k,v])=>[k,scopes[k]+" · "+v])));
    if(!opts.roots.project) body.append(el("p","需要项目入口时，启动命令加 --project 项目路径。"));
    const agents=checks("Agent",Object.fromEntries(opts.adapters.map(x=>[x,x])));
    const [plugins]=checks("可选观察",{plugins:"Claude Code 全局插件缓存与配置"});
    plugins.checked=false;
    const checked=boxes=>boxes.filter(b=>b.checked).map(b=>b.value);
    const run=button("开始只读检测",()=>scan({scopes:checked(roots),adapters:checked(agents),plugins:plugins.checked}),"primary");
    const validate=()=>{
      plugins.disabled=!checked(roots).includes("global");
      if(plugins.disabled) plugins.checked=false;
      run.disabled=!checked(roots).length||!checked(agents).length;
    };
    for(const b of [...roots,...agents]) b.onchange=validate;
    validate();
    body.append(run);
    if(!agents.length) body.append(el("p","未配置 Agent，请先检查 Hub 目录和 adapters。"));
  } catch {body.append(el("p","无法读取检测范围，请确认服务正在运行。"));}
}
async function scan(data) {
  const job=crypto.randomUUID();
  active=job;
  popup("正在检测"); body.append(el("p",data.scopes.map(x=>scopes[x]).join(" / ")+" · "+data.adapters.join(", ")),el("progress"),button("取消检测",cancel));
  try {
    const value=await api("scan",post({...data,job}));
    if(active!==job) return;
    if(value.status==="failed") throw new Error(value.ranges.map(r=>r.path+" · "+r.error).join(" / "));
    active=null;
    show(value);
  } catch(err) {
    if(active!==job) return;
    active=null;
    popup("检测未完成");
    body.append(el("p",err.message),el("p","保留先前结果，未切换到演示数据。"),button("重新选择范围",choose,"primary"));
  }
}
async function demo(){
  try{lessonBase=await api("demo");$("scenario").value="full";changeScenario();}catch{notice("演示数据读取失败，请检查服务。");}
}
$("start").onclick=$("again").onclick=choose;
$("demo").onclick=$("sample").onclick=demo;
const date = value=>new Date(value).toLocaleString("zh-CN",{hour12:false});
function show(value,historical=false) {
  dialog.close(); notice("");
  report=value; saved=historical;
  $("welcome").hidden=$("intro").hidden=true;
  $("dashboard").hidden=false;
  const sample=report.mode==="demo";
  $("lesson").hidden=!sample||historical;
  $("mode").textContent=(saved?"历史 · ":"")+(sample?"演示数据":"本机检测");
  $("mode").className=sample?"demo":"";
  $("title").textContent=saved?"历史快照":sample?"演示资产概览":"本机资产概览";
  $("stamp").textContent=date(report.time)+"  ·  "+report.id+(saved?"  ·  非实时结果":"");
  $("sample").hidden=sample;
  $("save").disabled=saved;
  $("save").textContent=saved?"已保存":"保存报告";
  const partial=report.status==="partial";
  $("coverage").className=partial?"partial":"";
  $("coverage").open=partial;
  $("summary").textContent=(partial?"部分完成":"已检查所选入口")+"　·　"+report.ranges.filter(x=>!x.error).length+"/"+report.ranges.length+" 个目录　·　"+(sample?"固定教学样例，未检测本机":"未主动运行 Skill")+"　查看范围与限制";
  $("limits").replaceChildren(...report.ranges.map(x=>el("p",scopes[x.scope]+" · "+x.agent+" · "+x.path+" — "+(x.error||x.count+" 个入口"))),...report.limitations.map(x=>el("p",x)));
  if(!sample) $("limits").append(button("调整范围并重试",choose));
  const agents=[...new Set(report.ranges.map(x=>x.agent))];
  $("agent").replaceChildren(new Option("全部 Agent",""),...agents.map(x=>new Option(x,x)));
  $("scope").replaceChildren(new Option("所有范围",""),...Object.entries(scopes).map(([k,v])=>new Option(v,k)));
  tab="assets"; clearFilters();
}
function linked(item,key) {
  if(key==="entries") return [item];
  if(key==="plugins") return [];
  return report.entries.filter(e=>item.source?e.source===item.source:e.path===item.path);
}
function detail(item,key) {
  popup(item.name);
  body.append(el("p",$("mode").textContent+" · "+date(report.time)));
  if(key==="plugins") {
    body.append(el("div",item.plugin+" · "+item.version+" · "+item.enabled+"\n"+item.path,"record"),el("p","缓存观察与文件型资产分开统计，不代表已加载。")); return;
  }
  const asset=report.assets.find(a=>a.source===item.source);
  if(asset) {
    body.append(el("h3","来源与登记"),el("div",asset.source+"\n"+(asset.keys.length?"登记标识 · "+asset.keys.join(", "):"未找到登记记录"),"record"));
  }
  const links=linked(item,key);
  body.append(el("h3","安装关系 · "+links.length));
  if(!links.length) body.append(el("p","所选范围内没有关联的已观察入口。"));
  for(const e of links) body.append(el("div",scopes[e.scope]+" · "+e.agent+" · "+e.kind+"\n"+e.path+"\n→ "+(e.source||"未确认来源")+"\nProfile 意图 · "+(e.profiles.join(", ")||"未匹配")+"\n"+(e.evidence?e.evidence.label+" · "+date(e.evidence.time):"宿主未验证"),"record"));
  body.append(el("p","证据仅适用于对应的 Agent 和入口。"));
  for(const i of report.issues.filter(i=>i===item||i.path===item.path||(i.source && i.source===item.source)))
    body.append(el("h3",i.kind),el("p",i.path),el("p",i.detail));
  if(asset && key!=="assets") body.append(button("查看关联资产",()=>detail(asset,"assets"),"primary"));
}
const headings={assets:["资产","真实来源","安装入口","登记状态"],entries:["入口","位置","Agent","范围"],issues:["对象","位置","证据","需要核对"],plugins:["组件","插件","版本","启用观察"]};
function render(){
  const agent=$("agent").value,scope=$("scope").value,q=$("search").value.trim().toLowerCase();
  $("cards").replaceChildren();
  for(const [key,name] of Object.entries(kinds)){
    const b=button(name,()=>{tab=key;clearFilters();},"metric"+(key==="issues"?" risk":""));
    b.setAttribute("aria-pressed",String(key===tab));
    b.append(el("strong",key==="plugins"&&!report.plugins.length?"—":report[key].length));
    $("cards").append(b);
  }
  $("agent").hidden=$("scope").hidden=["plugins","issues"].includes(tab);
  const list=$("list"); list.replaceChildren();
  const heading=el("div",null,"line heading");
  heading.append(...headings[tab].map(s=>el("span",s)));list.append(heading);
  let count=0;
  for(const item of report[tab]){
    const links=linked(item,tab);
    if((scope||agent)&&!links.some(e=>(!scope||scope===e.scope)&&(!agent||agent===e.agent))) continue;
    if(q&&![item.name,item.source,item.path,item.plugin,item.kind,item.detail,...(item.keys||[]),...links.flatMap(e=>[e.name,e.path,e.agent,...e.profiles])].some(v=>v&&v.toLowerCase().includes(q))) continue;
    const values=tab==="assets"?[item.name,item.source,links.length+" 个入口",item.keys.length?"已登记":"未登记"]:
      tab==="entries"?[item.name,item.path,item.agent,scopes[item.scope]+" · "+item.kind]:
      tab==="issues"?[item.name,item.path,"查看详情",item.kind]:[item.name,item.plugin,item.version,item.enabled];
    const row=button(null,()=>detail(item,tab),"line"+(tab==="issues"?" risk":""));
    for(const text of [...values,"›"]){const s=el("span",text);s.title=text;row.append(s);}
    list.append(row);count++;
  }
  $("listTitle").textContent=kinds[tab]+" · "+count;
  if(!count) list.append(el("div",q||agent||scope?"没有匹配项，点击重置清除筛选。":tab==="plugins"?"没有可展示的插件观察，请查看范围与限制。":"在已读取的范围内没有结果。","empty"));
}
function clearFilters() {
  $("search").value=$("scope").value=$("agent").value="";
  render();
}
$("clear").onclick=clearFilters;
$("search").oninput=$("agent").onchange=$("scope").onchange=render;
function historyData(){
  const saved=JSON.parse(localStorage.getItem(storeKey)||"[]");
  if(!Array.isArray(saved)) throw new Error();
  return saved;
}
$("save").onclick=()=>{
  popup("保存到此浏览器");
  body.append(el("p","本机历史包含原始路径和名称，仅在此浏览器的同一服务地址可见。分享时请使用脱敏导出。"),
    button("确认保存",()=>{
      try {
        const items=historyData();
        if(!items.some(x=>x.id===report.id)) localStorage.setItem(storeKey,JSON.stringify([report,...items]));
        dialog.close(); $("save").disabled=true; $("save").textContent="已保存"; notice("已保存本地快照。");
      } catch {
        popup("未保存"); body.append(el("p","浏览器存储不可用或空间不足。当前结果仍在，可关闭后重试。"));
      }
    },"primary"));
};
$("history").onclick=()=>{
  popup("历史报告");
  try {
    const items=historyData();
    if(!items.length) body.append(el("p","暂无本地快照。检测后可以保存报告。"));
    for(const item of items) body.append(button((item.mode==="demo"?"演示":"本机")+" · "+date(item.time)+" · "+item.assets.length+" 项资产",()=>show(item,true)));
  } catch {body.append(el("p","无法读取本地历史。"));}
};
// Use a whitelist. Never interpolate raw paths, project names, or diagnostic messages.
function redacted(r){
  const aliases=new Map();
  function alias(kind,value){
    if(value==null) return null;
    if(!aliases.has(kind)) aliases.set(kind,new Map());
    const map=aliases.get(kind);
    if(!map.has(value)) map.set(value,kind+"-"+(map.size+1));
    return map.get(value);
  }
  return {
    schema:1,id:r.id,time:r.time,mode:r.mode,status:r.status,scenario:r.scenario,
    ranges:r.ranges.map(x=>({scope:x.scope,agent:alias("agent",x.agent),root:alias("path",x.path),count:x.count,failed:!!x.error})),
    assets:r.assets.map(x=>({name:alias("name",x.name),source:alias("source",x.source),registered:!!x.keys.length})),
    entries:r.entries.map(x=>({name:alias("name",x.name),scope:x.scope,agent:alias("agent",x.agent),path:alias("path",x.path),source:alias("source",x.source),kind:x.kind,evidence:x.evidence?.label||"未验证",profiles:x.profiles.map(p=>alias("profile",p))})),
    issues:r.issues.map(x=>({kind:x.kind,name:alias("name",x.name),path:alias("path",x.path),source:alias("source",x.source)})),
    plugins:r.plugins.map(x=>({plugin:alias("plugin",x.plugin),component:alias("name",x.name),path:alias("path",x.path),version:alias("version",x.version),enabled:x.enabled})),
    counts:Object.fromEntries(Object.keys(kinds).map(k=>[k,r[k].length])),
    limitations:["按真实目录去重，插件另计。","仅文件和配置观察，宿主未验证。",r.status==="partial"?"部分读取失败，结果不完整。":"已读取所选入口。",r.plugins.length?"仅展示已观察的插件组件。":"无插件观察，不能判断是否安装。"]
  };
}
$("preview").onclick=()=>{
  popup("脱敏预览 · "+$("mode").textContent);
  const text=JSON.stringify(redacted(report),null,2);
  body.append(el("p","名称、路径、Agent 和来源已替换为报告内别名。仅导出下方内容。"),el("pre",text),
    button("下载 JSON",()=>{
      const a=el("a");
      const url=URL.createObjectURL(new Blob([text],{type:"application/json"}));
      a.href=url;a.download="skillhub-"+report.mode+"-"+report.id+".json";a.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    },"primary"));
};

const offline = Boolean(window.SKILLHUB_LESSON);
let lessonBase = null;
function changeScenario() {
  const scenario=$("scenario").value;
  const next=JSON.parse(JSON.stringify(lessonBase));
  next.scenario=scenario;
  next.id=lessonBase.id+"-"+scenario;
  if(scenario==="partial"){
    next.status="partial";
    next.ranges.push({scope:"project",agent:"sample-agent",path:"/demo/extra",count:null,error:"没有读取权限，数量未知"});
    next.limitations.push("新增目录无法读取，不可据此断言该目录没有安装。");
  }else if(scenario==="expired"){
    const e=next.entries.find(x=>x.name==="Writing Helper"&&x.scope==="project");
    e.evidence={label:"记录已过期",time:"2025-01-01T00:00:00Z"};
    next.limitations.push("Writing Helper 的项目识别记录已过期，不能证明今天的运行结果。");
  }
  show(next);
  if(scenario==="expired") {
    $("search").value="Writing Helper";render();
    $("coverage").open=true;
  }
}
$("scenario").onchange=changeScenario;
$("exercise").onclick=()=>{
  popup("课堂练习 · 读懂安装证据");
  for(const [label,desc] of [
    ["01　区分数量","独立资产、安装入口和插件组件分别有多少？为什么三个数字不能相加？"],
    ["02　追溯安装","搜索 Writing Helper，记录两个入口的 Agent 与来源。再检查同名的文稿校对，解释差异。"],
    ["03　核对异常","打开待核对问题，判断 Research Notes 发生了什么。切换部分失败和证据过期，分别指出不能证明的结论。"],
    ["04　提交练习","切回完整样例，点击脱敏导出。提交带 demo 标记的 JSON、一张关系截图，以及一条有依据的结论和一条仍待核实的判断。"]]){
    body.append(el("h3",label),el("p",desc));
  }
  body.append(button("开始查找 Writing Helper",()=>{
    dialog.close();tab="assets";clearFilters();$("search").value="Writing Helper";render();
  },"primary"));
};
if(offline) {
  $("history").hidden=$("save").hidden=$("again").hidden=true;
  lessonBase=window.SKILLHUB_LESSON;
  changeScenario();
} else if(location.hash==="#demo") demo();
