"use strict";
const $ = (id) => document.getElementById(id);
const icons = {
  book: "M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1v14",
  pulse: "M3 12h4l3-7 4 14 3-7h4M12 2a10 10 0 1 1-10 10A10 10 0 0 1 12 2",
  install:
    "M4 7h7m4 0h5M4 17h3m4 0h9M15 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M11 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  find: "M18 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M16 15l5 6",
  outward: "M6 18 18 6M7 6h11v11",
  home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  library: "M3 4h4v16H3z M10 4h3v16h-3z M16 5l4-1 3 15-4 1z",
  box: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7 5l9 5",
  branch:
    "M5 8v8 M5 12h9a5 5 0 005-5 M5 5a2 2 0 104 0 2 2 0 10-4 0 M3 18a2 2 0 104 0 2 2 0 10-4 0 M17 5a2 2 0 104 0 2 2 0 10-4 0",
  note: "M14 5l5 5M3 21l5-1L21 7l-5-5L4 15z M13 21h8",
  clock: "M3 12a9 9 0 109-9 9 9 0 00-8 5 M3 3v5h5 M12 7v6l4 2",
  scan: "M8 3H3v5 M16 3h5v5 M8 21H3v-5 M16 21h5v-5 M3 12h18",
  refresh:
    "M20 10a8 8 0 00-14-4L3 9 M3 4v5h5 M4 14a8 8 0 0014 4l3-3 M21 20v-5h-5",
  close: "M5 5l14 14 M5 19L19 5",
  chevron: "M6 9l6 6 6-6",
  plus: "M12 4v16 M4 12h16",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  folder: "M3 6v13h18V7H11L9 4H3zM3 9h18",
};
function icon(k) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(svg.namespaceURI, "path");
  p.setAttribute("d", icons[k]);
  svg.append(p);
  return svg;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((e) => e.prepend(icon(e.dataset.icon)));
const page = $("page"),
  modal = $("modal"),
  content = $("content");
let dialogLife = new AbortController();
let state,
  busy = false,
  focusRecord = "";
function node(tag, text, cls) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
function box(cls, ...children) {
  const d = node("div", null, cls);
  d.append(...children.filter(Boolean));
  return d;
}
const info = (title, sub, path) =>
  box(
    "info",
    node("h3", title),
    sub && node("p", sub),
    path && node("p", path, "path"),
  );
const badge = (s, kind = "") => node("span", s, "badge " + kind);
const actions = (...children) => box("actions", ...children);
const tip = (s, warn = false) => node("div", s, warn ? "tip warning" : "tip");
function btn(label, fn, cls = "", ico) {
  const b = node("button", label, cls);
  if (ico) b.prepend(icon(ico));
  b.onclick = () => {
    if (!busy) fn();
  };
  return b;
}
let fieldSequence = 0;
function input(parent, label, hint = "", value = "") {
  const x = node("input");
  x.placeholder = hint;
  x.value = value;
  x.autocomplete = "off";
  x.setAttribute("aria-label", label);
  const l = node("label", label);
  l.htmlFor = x.id = "field-" + ++fieldSequence;
  parent.append(l, x);
  return x;
}
function choice(parent, label, items, value) {
  const x = node("select");
  x.setAttribute("aria-label", label);
  const l = node("label", label);
  l.htmlFor = x.id = "field-" + ++fieldSequence;
  for (const [v, t] of items) x.add(new Option(t, v));
  if (value) x.value = value;
  parent.append(l, x);
  return x;
}
function checks(parent, title, items, selected) {
  const field = node("fieldset"),
    options = box("options"),
    controls = [];
  field.append(node("legend", title), options);
  parent.append(field);
  for (const [key, name] of items) {
    const x = node("input");
    x.type = "checkbox";
    x.value = key;
    x.checked = selected.includes(key);
    controls.push(x);
    const l = node("label", null, "option");
    l.append(x, document.createTextNode(name));
    options.append(l);
  }
  return () => controls.filter((x) => x.checked).map((x) => x.value);
}
function show(title, wide = false) {
  if (busy) return;
  modal.classList.toggle("focusedDialog", wide);
  dialogLife.abort();
  dialogLife = new AbortController();
  $("modalTitle").textContent = title;
  $("modalTitle").title = title;
  content.replaceChildren();
  $("error").hidden = true;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function notice(message, warn = false) {
  const e = $("notice");
  e.hidden = !message;
  e.textContent = message || "";
  e.className = warn ? "warning" : "";
}
function error(e) {
  if (modal.open) {
    $("error").hidden = false;
    $("error").textContent = e.message;
    $("error").scrollIntoView({ block: "nearest" });
  } else notice(e.message, true);
}
async function api(route, data) {
  const res = await fetch(
    "/api/" + route,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Skill-Hub": "studio",
          },
          body: JSON.stringify(data),
        },
  );
  const obj = await res.json();
  if (!res.ok || obj.ok === false)
    throw Error(obj.error || "请求失败，请刷新重试。");
  return obj;
}
async function reload() {
  state = await api("state");
  render();
}
async function run(button, task, done) {
  if (busy) return;
  const saved = [...button.childNodes];
  busy = true;
  button.disabled = true;
  button.textContent = "处理中…";
  $("error").hidden = true;
  try {
    const result = await task();
    busy = false;
    await done(result);
  } catch (e) {
    error(e);
  } finally {
    busy = false;
    button.disabled = false;
    button.replaceChildren(...saved);
  }
}
function submit(label, task, done, cls = "primary", ico) {
  const b = btn(label, () => run(b, task, done), cls, ico);
  return b;
}
function finish(section, message, next) {
  modal.close();
  if (location.hash !== "#" + section)
    history.pushState(null, "", "#" + section);
  window.scrollTo(0, 0);
  reload()
    .then(() => {
      notice(message);
      if (next) next();
    })
    .catch(error);
}
function go(section) {
  if (location.hash === "#" + section) render();
  else location.hash = section;
}
function heading(title, sub, ...buttons) {
  page.append(
    box(
      "heading",
      box("info", node("h2", title), node("p", sub)),
      actions(...buttons),
    ),
  );
}
function panel() {
  const p = box("panel");
  page.append(p);
  return p;
}
function empty(parent, title, sub, ...buttons) {
  parent.append(box("empty", info(title, sub), actions(...buttons)));
}
function importDialog(project = null) {
  show(state.practice ? "加入技能库" : "添加本地 Skill");
  const form = content;
  function imported(data) {
    const key = data.item.key;
    const installed = state.catalog.items.some(
      (s) => s.source === data.item.source && s.entries.length,
    );
    resetLibraryFilters({ q: key, scope: installed ? "installed" : "none" });
    finish(
      installed ? "installed" : "downloads",
      key + " 已加入技能库。此次没有新增安装。",
      () => {
        const item = state.catalog.items.find(
          (s) => s.keys.includes(key) && s.source === data.item.source,
        );
        if (!item) return;
        show("已加入技能库");
        content.append(
          info(key, "已保存来源，原有安装保持不变。", item.source),
          actions(
            skillActions(item, { project }),
            btn("完成", () => modal.close()),
          ),
        );
      },
    );
  }
  form.append(
    node(
      "p",
      state.practice
        ? "选择示例加入技能库。此步不会安装到练习项目。"
        : "填写包含 SKILL.md 的目录。只记住原文件位置，不移动文件，也不会安装到 Agent。",
    ),
  );
  const source = state.practice
    ? choice(
        form,
        "示例来源",
        state.examples.map((s) => [s, s.split(/[\\/]/).pop()]),
        state.examples.find((s) => !state.library.some((x) => x.source === s)),
      )
    : input(form, "原文件目录", "粘贴包含 SKILL.md 的目录路径");
  const key = input(form, "Skill 名称（可选）", "默认使用原文件夹名");
  form.append(
    actions(
      submit(
        state.practice ? "确认加入" : "保存本地目录",
        () =>
          api("local", {
            source: source.value.trim(),
            key: key.value.trim(),
          }),
        imported,
      ),
    ),
  );
}
// Only explicitly created Studio bundles are personal. Older profiles stay usable
// under their own heading, including any existing project assignments.
const myBundles = () => state.profiles.filter((p) => p.managed);
const hasMember = (p, s) => s.keys.some((key) => p.skills.includes(key));
const memberRefs = (items) => items.map((s) => ({ key: s.key, id: s.id }));
const bundleAgents = (p) => p.adapters.map(agent).join("、");
const bundleSummary = (p) => p.skills.length + " 个 Skill · " + bundleAgents(p);
function bundle(base = null, item = null) {
  show(base ? "复制为新套装" : item ? "创建套装并加入" : "创建套装");
  if (item)
    content.append(
      info(item.name, "创建后将加入这份 Skill。", localPath(item.source)),
    );
  else if (!base)
    content.append(
      node(
        "p",
        "先给套装起个名字，再选择 Skill。也可以先留空，稍后从我的技能添加。",
      ),
    );
  if (base)
    content.append(
      node("p", "另存一份可编辑的套装。原套装和已安装的项目保持不变。"),
    );
  const name = input(
    content,
    "套装名称",
    "例如 写作工具",
    base ? base.name.slice(0, 74) + "-副本" : "",
  );
  name.maxLength = 80;
  const initial = base ? [...base.skills] : [];
  if (item && !initial.includes(item.key)) initial.push(item.key);
  const options = base
    ? state.library.filter(
        (s) =>
          s.available &&
          state.catalog.items.some(
            (x) => x.keys.includes(s.key) && x.manageable,
          ),
      )
    : [];
  let selected = () => initial;
  if (base) {
    const missing = base.skills.filter(
      (key) => !options.some((s) => s.key === key),
    );
    if (missing.length)
      content.append(
        tip(
          "以下原件不可用，复制时会跳过。请核对后再保存。" + missing.join("、"),
          true,
        ),
      );
    selected = checks(
      content,
      "选择要保留的 Skill",
      options.map((s) => [s.key, s.name + " · " + localPath(s.source)]),
      initial,
    );
  }
  const targets = Object.keys(state.catalog.targets);
  const agents = checks(
    content,
    "分发时使用的 Agent",
    targets.map((a) => [a, agent(a)]),
    base
      ? base.adapters
      : targets.filter((a) => ["codex", "claude-code"].includes(a)),
  );
  content.lastElementChild.classList.add("bundleAgents");
  content.append(
    node(
      "p",
      "创建只保存清单。以后点“分发到项目”，预览并确认后才会安装。",
      "marketNote",
    ),
  );
  const create = submit(
    base ? "保存副本" : item ? "创建并加入" : "创建并选择 Skill",
    () => {
      if (!name.value.trim()) throw Error("请填写套装名称。");
      if (!agents().length) throw Error("请至少选择一个分发时使用的 Agent。");
      const skills = selected();
      if (item && !skills.includes(item.key))
        throw Error("请勾选本次要加入的 Skill。");
      const sources = Object.fromEntries(
        skills.map((key) => [
          key,
          state.catalog.items.find((s) => s.keys.includes(key))?.id,
        ]),
      );
      return api("profile", {
        name: name.value.trim(),
        agents: agents(),
        skills,
        sources,
        empty: !skills.length,
      });
    },
    ({ name }) => {
      if (item) return memberSaved(name, item);
      finish("bundles", "已创建“" + name + "”，没有新增安装。", () => {
        const saved = myBundles().find((p) => p.name === name);
        if (saved && !saved.skills.length) pickMembers(saved);
      });
    },
  );
  content.append(
    box(
      "decisionBar",
      btn("取消", () => modal.close()),
      create,
    ),
  );
  name.focus();
}

function memberSaved(name, item) {
  return reload().then(() => {
    if (!modal.open) return;
    show("已加入套装");
    const saved = myBundles().find((p) => p.name === name);
    content.append(
      info(name, item.name + " 已加入。只更新了清单，已有安装保持不变。"),
      actions(
        btn("查看套装", () => {
          modal.close();
          go("bundles");
        }),
        btn("完成", () => modal.close(), "primary"),
      ),
    );
    if (saved) content.prepend(badge(bundleSummary(saved)));
  });
}
function addMembers(p, selected) {
  return api("profile-add", {
    name: p.name,
    revision: p.revision,
    items: memberRefs(selected),
  });
}
function joinButton(s, cls = "mini", back = null) {
  const action = btn("加入套装", () => joinBundle(s, back), cls);
  const names = myBundles()
    .filter((p) => hasMember(p, s))
    .map((p) => p.name);
  if (names.length) action.title = "已加入 " + names.join("、");
  if (!s.manageable)
    action.title =
      s.origin === "plugin" ? "插件缓存不能加入套装" : "请先核对原文件目录";
  return action;
}
function joinBundle(s, back = null) {
  if (!s.manageable || (!s.key && state.practice)) {
    show("加入套装");
    content.append(
      info(s.name, null, localPath(s.source)),
      tip(
        s.origin === "plugin"
          ? "此 Skill 由插件管理。请使用独立的原文件目录加入套装。"
          : state.practice
            ? "请先从练习示例添加这份 Skill。"
            : "请先检查原文件目录和 SKILL.md，恢复后再加入套装。",
        true,
      ),
    );
    if (back) content.append(actions(btn("返回路径", back)));
    return;
  }
  if (!s.key) return adopt(s, null, null, joinBundle, back, "返回路径");
  show("加入套装");
  content.append(
    info(
      s.name,
      "选择要加入的套装。不会安装，也不会改变 Skill 的调用顺序。",
      localPath(s.source),
    ),
  );
  const mine = myBundles();
  if (!mine.length)
    content.append(
      tip("你还没有创建套装。创建后，这份 Skill 会成为第一个成员。"),
    );
  const list = box("bundleChoices");
  for (const p of mine) {
    const included = hasMember(p, s);
    const action = included
      ? badge("已加入")
      : p.linked
        ? btn("复制后加入", () => bundle(p, s), "mini")
        : submit(
            "加入",
            () => addMembers(p, [s]),
            () => memberSaved(p.name, s),
            "primary mini",
          );
    list.append(
      box(
        "row",
        info(
          p.name,
          bundleSummary(p) + (p.linked ? " · 已关联项目，保留原清单" : ""),
        ),
        action,
      ),
    );
  }
  content.append(
    list,
    box(
      "decisionBar",
      back ? btn("返回路径", back) : btn("取消", () => modal.close()),
      btn(
        "创建新套装",
        () => bundle(null, s),
        mine.length ? "" : "primary",
        "plus",
      ),
    ),
  );
}
function pickMembers(p, selected = new Set(), query = "") {
  show("选择 Skill", true);
  content.append(info(p.name, "勾选要加入的 Skill。只更新套装，不会安装。"));
  const field = input(content, "搜索我的技能", "输入名称或原文件目录", query);
  field.type = "search";
  const list = box("memberList");
  const total = node("span", "", "memberCount");
  const save = submit(
    "加入套装",
    () => {
      const additions = state.catalog.items.filter((s) => selected.has(s.id));
      if (!additions.length || additions.length !== selected.size)
        throw Error("请核对所选 Skill 后再加入。");
      return addMembers(p, additions);
    },
    ({ name, added }) =>
      finish(
        "bundles",
        "已将 " + added + " 个 Skill 加入“" + name + "”，没有新增安装。",
      ),
  );
  const available = state.catalog.items
    .filter((s) => s.manageable && (s.key || !state.practice))
    .sort(
      (a, b) =>
        Number(!!b.key) - Number(!!a.key) || a.name.localeCompare(b.name, "zh"),
    );
  function summary() {
    total.textContent = "已选 " + selected.size + " 个";
    save.disabled = !selected.size;
  }
  function draw() {
    const q = field.value.trim().toLowerCase();
    list.replaceChildren();
    for (const s of available) {
      if (
        q &&
        !(s.name + " " + s.source + " " + s.keys.join(" "))
          .toLowerCase()
          .includes(q)
      )
        continue;
      const entry = info(s.name, null, localPath(s.source));
      if (!s.key) {
        list.append(
          box(
            "memberPick",
            entry,
            btn(
              "保存目录后选择",
              () =>
                adopt(
                  s,
                  null,
                  null,
                  (item) => {
                    const fresh = myBundles().find((x) => x.name === p.name);
                    if (
                      !fresh ||
                      p.revision !== fresh.revision ||
                      fresh.linked
                    ) {
                      modal.close();
                      notice("套装已变化，请重新选择。", true);
                      return;
                    }
                    selected.add(item.id);
                    pickMembers(fresh, selected, field.value);
                  },
                  () => pickMembers(p, selected, field.value),
                ),
              "mini",
            ),
          ),
        );
      } else {
        const row = node("label", null, "memberPick");
        const check = node("input");
        check.type = "checkbox";
        check.value = s.key;
        check.setAttribute("aria-label", s.name);
        check.disabled = hasMember(p, s);
        check.checked = check.disabled || selected.has(s.id);
        check.onchange = () => {
          if (check.checked) selected.add(s.id);
          else selected.delete(s.id);
          summary();
        };
        row.append(check, entry);
        if (check.disabled) row.append(badge("已加入"));
        list.append(row);
      }
    }
    if (!list.childElementCount)
      empty(
        list,
        q ? "没有匹配的 Skill" : "还没有可加入的 Skill",
        q
          ? "换个关键词再试。"
          : "先在“我的技能”添加一份 Skill，再点“安装管理 → 加入套装”。",
        !q &&
          btn("去我的技能", () => {
            modal.close();
            go("library");
          }),
      );
    summary();
  }
  field.oninput = draw;
  content.append(
    list,
    box(
      "decisionBar",
      total,
      btn("稍后再选", () => modal.close()),
      save,
    ),
  );
  draw();
  field.focus();
}

function associate(
  profile,
  folder = state.suggested,
  resume = false,
  back = null,
) {
  show("添加项目目录");
  if (back)
    content.append(
      tip(
        "这里仅添加新位置，旧项目记录仍保留。保存不会移动文件、迁移套装或更改安装。",
      ),
    );
  else
    content.append(
      node(
        "p",
        state.practice
          ? "保存练习项目的目录。此步不会安装 Skill。"
          : "添加后可以查看这个项目已装的 Skill，也可以在安装时选它。保存目录不会安装 Skill。",
      ),
    );
  const target = input(
    content,
    "项目目录",
    "粘贴项目的完整路径",
    !state.practice && folder === state.suggested && !state.can_add_startup
      ? ""
      : folder,
  );
  target.readOnly = state.practice;
  if (state.folder_picker) {
    const row = box(
      "pickLine",
      target,
      folderPicker((path) => {
        target.value = path;
      }),
    );
    content.append(row);
  }
  content.append(
    actions(
      back && btn("返回安装检查", back),
      submit(
        "保存项目目录",
        () => api("project", { project: target.value.trim() }),
        (data) => {
          preferredProject = data.project;
          finish(
            "projects",
            "已保存项目目录。此次没有新增安装。",
            profile || resume ? () => distribute(data.project, profile) : null,
          );
        },
      ),
    ),
  );
}
function distribute(project, profile) {
  // Existing local configurations require an explicit selection in their group.
  const kits = state.profiles.filter(
    (p) => p.skills.length && (p.managed || p.name === profile),
  );
  if (!kits.length) {
    show("分发套装");
    content.append(
      tip("先创建套装并加入 Skill，再选择项目分发。"),
      actions(
        btn(
          "去套装管理",
          () => {
            modal.close();
            go("bundles");
          },
          "primary",
        ),
      ),
    );
    return;
  }
  if (!state.projects.length) {
    associate(profile || null, state.suggested, true);
    return;
  }
  show("分发套装");
  const dest = choice(
    content,
    "目标项目",
    [["", "请选择项目"], ...state.projects.map((x) => [x.path, x.path])],
    project,
  );
  const kit = choice(
    content,
    "选择套装",
    [
      ["", "请选择套装"],
      ...kits.map((x) => [
        x.name,
        x.name + " · " + x.skills.length + " 项 Skill",
      ]),
    ],
    profile,
  );
  const details = node("p", "", "bundlePreview");
  const plan = submit(
    "预览分发",
    () => api("install-plan", { project: dest.value, profile: kit.value }),
    (r) => preview(r.plan),
  );
  function summary() {
    const item = kits.find((p) => p.name === kit.value);
    details.textContent = item
      ? bundleAgents(item) + "  /  " + item.skills.join("、")
      : "";
    plan.disabled = !item || !dest.value;
  }
  kit.onchange = dest.onchange = summary;
  summary();
  content.append(
    details,
    tip("先生成预览。确认前不会在项目里创建链接。"),
    actions(
      btn("添加项目目录", () => associate(kit.value, state.suggested, true)),
      plan,
    ),
  );
}

const agent = (x) =>
  state.catalog.agent_names[x] || state.catalog.manual_agents[x] || x;
function agentFilters() {
  return [
    ["", "所有 Agent"],
    ...Object.entries(state.catalog.agent_names),
    ...Object.entries(state.catalog.manual_agents).map(([k, v]) => [
      k,
      v + " · 应用内管理",
    ]),
  ];
}

function manualHelp(key, item) {
  show(agent(key) + " · 应用内管理");
  const bot = key === "grok-bot";
  content.append(
    tip(
      bot
        ? "在 Grok Bot 的 Connect apps 中查看并启用 Private skills。需要创建技能时，在对话中说明步骤并让 Bot 保存。"
        : "在 Kimi Work 的技能页面查看、创建或启用技能。需要自定义时，先核对本地内容，再按应用提示添加。",
    ),
    node(
      "p",
      bot
        ? "Grok Build 使用单独的本机目录。这里无法确认 Grok Bot 账号中启用了哪些技能。"
        : "Kimi Code 使用单独的本机目录。Kimi Work 的账号状态请在应用中核对。",
      "helpLine",
    ),
    node("p", "Skill Hub 不会向应用发送文件或把缓存计作安装。", "helpLine"),
    marketLink(
      bot
        ? "https://docs.grok.com/grok-bot/skills-routines-and-automations"
        : "https://www.kimi.com/help/plugins-and-skills/what-are-skills",
      "查看官方技能说明",
    ),
  );
  if (item)
    content.append(
      sourcePanel(item.s),
      actions(
        btn("返回安装", () =>
          singleDialog(item.s, item.project, item.scope, item.selected),
        ),
        btn("查看与学习", () => studySkill(item.s, item.project), "primary"),
      ),
    );
}
function sharedLabel(entries) {
  const shared = [...new Set(entries.flatMap((e) => e.shared || []))];
  return shared.length
    ? "共享目录 · " + shared.map(agent).join("、") + " 也可能读取，调用未验证"
    : "";
}
function projectType(path) {
  return state.catalog.discovery.projects[path] === "worktree" ? "工作树" : "";
}
function installedProjects() {
  return [...projectInstallations(state.catalog.items)].sort(
    ([a], [b]) =>
      Number(!!projectType(a)) - Number(!!projectType(b)) ||
      shortName(a).localeCompare(shortName(b), "zh-CN") ||
      a.localeCompare(b),
  );
}
function projectScopeNote() {
  const { parents, skipped, limited } = state.catalog.discovery;
  const wrap = node("details", null, "scanParents");
  const warning = limited || skipped.length;
  wrap.append(
    node("summary", warning ? "项目扫描范围 · 部分目录未检查" : "项目扫描范围"),
  );
  wrap.append(
    node(
      "p",
      "每次打开或刷新时检查启动目录、已添加的项目及以下常用目录。仅识别 Agent 的技能文件夹，不搜索整个磁盘。其他位置可点“添加项目目录”。",
    ),
  );
  for (const root of parents)
    wrap.append(
      node(
        "code",
        localPath(root.path) + " · 向下 " + root.depth + " 层",
        "realPath",
      ),
    );
  if (limited)
    wrap.append(tip("已达扫描上限，请单独添加需要核对的项目。", true));
  if (skipped.length)
    wrap.append(tip(skipped.length + " 个目录未能读取。", true));
  return wrap;
}

function preview(plan) {
  show("确认分发计划");
  const count = (k) => plan.actions.filter((a) => a.action === k).length;
  content.append(
    info(
      plan.profile,
      "新增 " +
        count("create") +
        "　保留 " +
        count("keep") +
        "　冲突 " +
        count("conflict"),
      plan.project,
    ),
  );
  for (const item of plan.actions) {
    const label = { create: "新增", keep: "保留", conflict: "冲突" }[
      item.action
    ];
    content.append(
      box(
        "row",
        info(
          agent(item.adapter) + " · " + item.destination.split(/[\\/]/).pop(),
          "来源　" + item.source,
          item.destination,
        ),
        badge(label, item.action === "conflict" ? "warn" : ""),
      ),
    );
  }
  if (plan.conflicts.length) {
    content.append(
      tip(
        "目标有同名文件或其他来源。整份计划已停止，请先核对来源，工作台不会覆盖它。",
        true,
      ),
    );
    return;
  }
  content.append(
    tip("确认后将登记分配关系，只创建缺少的链接。不会执行 Skill。"),
  );
  const apply = submit(
    "确认安装",
    () => api("apply-plan", { plan_id: plan.id }),
    (data) => {
      focusRecord = data.record.id;
      finish(
        "projects",
        "安装已验证。新增 " +
          data.record.created.length +
          " 个，保留 " +
          data.record.unchanged.length +
          " 个。",
        () => recordDialog(data.record),
      );
    },
  );
  content.append(
    actions(
      apply,
      btn("返回调整", () => distribute(plan.project, plan.profile)),
    ),
  );
}
function recordDialog(r) {
  show(
    r.rolled_back_at
      ? "已撤销的分发"
      : r.status === "verified"
        ? "安装完成并验证"
        : "需要核对",
  );
  content.append(
    info(
      r.scope === "global"
        ? "全局安装 · 当前用户"
        : "项目安装 · " + shortName(r.project),
      "记录号　" + r.id,
      r.project,
    ),
    tip(
      "新增 " +
        r.created.length +
        " 个安装位置，保留 " +
        r.unchanged.length +
        " 个。这里验证的是文件和链接，Agent 是否加载需在宿主中确认。",
    ),
  );
  if (r.scope !== "profile") {
    const original = (r.created[0] || r.unchanged[0])?.source;
    if (original) content.append(pathCard("原文件目录", original));
  }
  for (const [items, text] of [
    [r.created, "本次新增"],
    [r.unchanged, "原有保留"],
  ]) {
    for (const item of items)
      content.append(
        box(
          "row",
          r.scope === "profile"
            ? info(text, item.path, item.source)
            : info(text, null, item.path),
        ),
      );
  }
  if (r.rolled_back_at) {
    content.append(tip("已于 " + time(r.rolled_back_at) + " 撤销。"));
    return;
  }
  const feedback = box("feedback");
  const verify = submit(
    "重新核验",
    () => api("verify", { record_id: r.id }),
    (data) => {
      const v = data.verification;
      feedback.replaceChildren(
        tip(
          v.undo_available
            ? "安装路径和分配记录一致，可撤销。"
            : "安装路径或分配记录已变化。请核对后再操作。",
          !v.undo_available,
        ),
      );
      for (const test of v.checks.filter((x) => !x.ok))
        feedback.append(
          node(
            "p",
            test.path + (test.reason ? " · " + test.reason : ""),
            "path",
          ),
        );
      undo.disabled = !v.undo_available;
    },
  );
  const undo = btn(
    "撤销本次安装",
    () => {
      show("确认撤销");
      content.append(
        info(
          r.scope === "global"
            ? "全局安装 · 影响当前用户的多个项目"
            : "项目安装 · " + r.project,
          "只撤销本次分配并移除仍由本次创建的 " +
            r.created.length +
            " 个链接，保留 " +
            r.unchanged.length +
            " 个已有位置和全部原文件。",
          r.id,
        ),
        tip("检测到后续改动时将停止撤销。", true),
        actions(
          submit(
            r.scope === "global" ? "确认撤销全局安装" : "确认撤销",
            () =>
              api("undo", {
                record_id: r.id,
                confirm_global: r.scope === "global",
              }),
            () => {
              resetLibraryFilters();
              focusRecord = r.id;
              finish(
                "history",
                r.scope === "profile"
                  ? "撤销完成。已恢复先前的项目分配，来源仍保存在技能库。"
                  : "已撤销本次安装。原有路径与真实来源均已保留。",
              );
            },
            "danger",
          ),
          btn("返回", () => recordDialog(r)),
        ),
      );
    },
    "danger",
  );
  content.append(
    feedback,
    actions(
      verify,
      undo,
      btn(r.scope === "global" ? "查看全局安装" : "查看项目安装", () => {
        modal.close();
        if (r.scope !== "global") preferredProject = r.project;
        go(r.scope === "global" ? "installs" : "projects");
      }),
    ),
  );
}
function time(iso) {
  return new Date(iso).toLocaleString("zh-CN", { hour12: false });
}
function records(items, parent) {
  if (!items.length) {
    empty(
      parent,
      "还没有分发记录",
      "安装完成后，可在这里核对变更、验证或撤销。",
    );
    return;
  }
  for (const r of items) {
    parent.append(
      box(
        "row",
        info(
          (r.scope === "global"
            ? "全局安装"
            : "项目安装 · " + shortName(r.project)) +
            " · " +
            (r.profile ||
              shortName((r.created[0] || r.unchanged[0])?.path || "单项分发")),
          time(r.created_at) +
            "　新增 " +
            r.created.length +
            "　保留 " +
            r.unchanged.length,
          r.id,
        ),
        badge(
          r.rolled_back_at
            ? "已撤销"
            : r.status === "verified"
              ? "安装时已验证"
              : "安装尚未验证",
          r.rolled_back_at ? "dim" : "",
        ),
        btn(r.rolled_back_at ? "查看记录" : "核验与撤销", () =>
          recordDialog(r),
        ),
      ),
    );
  }
}
// Home uses the same catalog identities and actions as the full library.
function homeMetrics() {
  const { installed, waiting } = skillGroups(state.catalog.items);
  const metrics = box("metrics");
  for (const [label, count, route, glyph] of [
    ["已安装", installed.length, "installed", "install"],
    [state.practice ? "未安装" : "已下载未安装", waiting.length, "downloads", "folder"],
    ["我的套装", myBundles().length, "bundles", "box"],
    ["操作记录", state.records.length, "history", "clock"],
  ]) {
    const button = btn(label, () => go(route), "metric");
    button.append(icon(glyph), node("b", count));
    metrics.append(button);
  }
  return metrics;
}

function homeWorkspace(items) {
  const search = node("input");
  search.type = "search";
  search.placeholder = "搜索名称或原件路径";
  search.setAttribute("aria-label", "搜索本机 Skill");
  const findings = box("homeChoices");
  findings.setAttribute("role", "group");
  findings.setAttribute("aria-label", "本机 Skill");
  const selected = box("homeSelected");
  const summary = node("small");
  summary.setAttribute("role", "status");
  const browseAll = btn("打开列表", () => go("library"), "quiet");
  browseAll.append(icon("arrow"));
  const left = box(
    "homeBrowser",
    box("homeLabel", node("h2", "我的技能"), summary, browseAll),
    box("homeSearch", icon("find"), search),
    findings,
  );

  function choose(item, current) {
    for (const row of findings.querySelectorAll(".homeChoice")) {
      row.setAttribute("aria-pressed", String(row === current));
      row.tabIndex = row === current ? 0 : -1;
    }
    const path = node("code", localPath(item.source));
    path.title = item.source;
    const title = box(
      "homeTarget",
      node("h2", item.name),
      badge(item.entries.length ? "已安装" : "已下载未安装"),
    );
    selected.dataset.item = item.id;
    title.prepend(quickStar(item));
    selected.replaceChildren(title, path, personalFacts(item, true));
    if (!item.available)
      selected.append(
        tip("原件不可读。请核对目录后刷新，暂时无法学习或体检。", true),
      );
    const tools = skillActions(item);
    const menu = box("homeActions");
    const actionDetails = [
      ["primary", "book", "读源文件、拆解流程、查看版本记录"],
      ["manageButton", "install", item.entries.length
        ? "查看真源、链接与安装位置"
        : "选择 Agent 和安装位置，预览后确认"],
      ["usageAction", "clock", "按 Agent 查看这份 Skill 的调用和读取次数"],
      ["notesAction", "note", "写使用备注、选标签、收藏和评分"],
      ["healthAction", "pulse", !item.available
        ? "请先检查原件"
        : state.local_audit
          ? "用 Skill Engineering 检查质量与风险"
          : "生成请求，交给 Agent 做体检"],
    ];
    for (const action of [...tools.children]) {
      const label = action.textContent;
      const [, symbol, hint] = actionDetails.find(([cls]) =>
        action.classList.contains(cls),
      );
      action.setAttribute("aria-label", label);
      action.setAttribute("aria-description", hint);
      action.className = "homeAction " + (symbol === "pulse" ? "pulseAction" : symbol);
      action.replaceChildren(
        box("homeSymbol", icon(symbol)),
        box("homeCaption", node("strong", label), node("span", hint)),
        icon("arrow"),
      );
      menu.append(action);
    }
    selected.append(menu);
  }

  function draw() {
    const query = search.value.trim().toLowerCase();
    const matches = query
      ? items.filter((s) =>
          [s.name, s.source, localPath(s.source), ...noteTerms(s)].some((text) =>
            text.toLowerCase().includes(query),
          ),
        )
      : items;
    summary.textContent = matches.length + " 份";
    findings.replaceChildren();
    findings.scrollTop = 0;
    if (!matches.length) {
      const clear = btn("清除搜索", () => {
        search.value = "";
        draw();
        search.focus();
      }, "mini");
      findings.append(box("homeNoMatch", node("p", "没有匹配的本机 Skill"), clear));
      selected.replaceChildren(
        box("homeNoMatch", icon("find"), node("h3", "换个关键词试试"),
          node("p", "也可以点上方「找 Skill」浏览公开来源。")),
      );
      return;
    }
    let offset = 0;
    function more() {
      for (const item of matches.slice(offset, offset + 40)) {
        const row = btn("", () => choose(item, row), "homeChoice");
        const path = node("span", localPath(item.source));
        row.title = item.source;
        row.tabIndex = -1;
        row.append(
          box("homeChoiceText", node("strong", item.name), path),
          icon("chevron"),
        );
        row.setAttribute("aria-pressed", "false");
        findings.append(row);
        if (!offset) choose(item, row);
        offset++;
      }
      if (offset < matches.length) {
        const next = btn("显示更多", () => {
          next.remove();
          const start = offset;
          more();
          findings.children[start].focus();
        }, "quiet mini");
        findings.append(next);
      }
    }
    more();
  }

  findings.onkeydown = (event) => {
    if (!["ArrowUp", "ArrowDown"].includes(event.key)) return;
    const row = event.target.closest(".homeChoice");
    if (!row) return;
    event.preventDefault();
    const next = event.key === "ArrowUp" ? row.previousElementSibling : row.nextElementSibling;
    if (!next) return;
    next.focus();
    if (next.classList.contains("homeChoice")) next.click();
  };
  search.oninput = draw;
  draw();
  return box("homeWorkspace", left, selected);
}

function overview() {
  if (state.practice) return practiceOverview();
  $("hero").hidden = false;
  $("hero").classList.add("homeBanner");
  $("heroNote").textContent = "本地 Skill 学习与管理工作台";
  $("heroTitle").textContent = "找到 Skill，读懂再安装";
  $("heroDesc").textContent = "拆解文件和流程，检查质量与安全风险，再决定让哪些 Agent 使用。";
  $("heroActions").replaceChildren(
    btn("找 Skill", () => openMarket(), "primary", "find"),
    btn("添加本地 Skill", () => importDialog(), "", "plus"),
  );
  const items = state.catalog.items;
  const main = box("homeOverview", homeMetrics());
  if (items.length) {
    const ordered = [...items].sort((a, b) => Number(b.available) - Number(a.available));
    main.append(homeWorkspace(ordered));
  } else {
    const intro = box("homeIntro");
    for (const [symbol, title, text] of [
      ["book", "先下载，随时学习", "点「找 Skill」选择下载到技能库。打开源文件夹，对照流程图读懂它。"],
      ["pulse", "使用前做一次体检", "选中原件后点「健康体检」，查看问题与建议，或把请求交给 Agent。"],
      ["install", "按需安装到 Agent", "点「安装管理」选全局或具体项目，预览路径再确认。只想学习可以不安装。"],
    ])
      intro.append(box("homeStep", icon(symbol), node("h3", title), node("p", text)));
    main.append(box("homeWelcome", node("h2", "当前检查范围内还没有 Skill"), intro));
  }
  main.append(alertsStrip());
  page.append(main);
}

function practiceOverview() {
  const hasSkills = state.library.some((x) => x.available),
    hasKit = myBundles().some((p) => p.skills.length),
    hasProject = state.projects.length > 0;
  const installed = state.records.some((r) => !r.rolled_back_at);
  $("hero").hidden = false;
  $("heroNote").textContent = "SKILL CAMP   /   12";
  $("heroTitle").textContent = "练习一次完整的分发";
  $("heroDesc").textContent =
    "用示例 Skill 体验安装、核验与撤销。所有操作都留在独立练习目录。";
  const next = !hasSkills
    ? btn("加入技能库", () => importDialog(), "primary", "plus")
    : !hasKit
      ? myBundles().length
        ? btn("选择 Skill", () => go("bundles"), "primary", "box")
        : btn("创建套装", () => bundle(), "primary", "plus")
      : !hasProject
        ? btn("添加项目目录", () => associate(), "primary", "plus")
        : btn("分发套装", () => distribute(), "primary", "branch");
  $("heroActions").replaceChildren(
    next,
    btn("查看练习步骤", () => lesson(), "", "box"),
  );
  page.append(homeMetrics());
  heading(
    "批量安装流程",
    "单个 Skill 可以在“我的技能”点“安装管理”。需要一次安装多个时，再创建套装。",
  );
  const list = panel();
  const steps = [
    [
      "选择 Skill 来源",
      "记住已有的本机原件目录，这一步不会安装",
      hasSkills,
      state.practice ? "加入技能库" : "添加本地 Skill",
      () => importDialog(),
    ],
    [
      "创建套装",
      "先命名并选择 Agent，再选择 Skill",
      hasKit,
      "创建套装",
      () => bundle(),
      false,
    ],
    [
      "选择目标项目",
      "只保存项目目录，确认安装时才创建链接",
      hasProject,
      "添加项目目录",
      () => associate(),
    ],
    [
      "预览与分发",
      "查看新增、保留和冲突的路径",
      installed,
      "分发套装",
      () => distribute(),
      !hasKit || !hasProject,
    ],
    [
      "核验与撤销",
      "重新打开工作台，仍可按记录操作",
      false,
      "查看记录",
      () => go("history"),
      !state.records.length,
    ],
  ];
  steps.forEach(([name, sub, done, label, act, disabled], i) => {
    const b = btn(label, act);
    b.disabled = !!disabled;
    list.append(
      box(
        "row",
        node("span", done ? "✓" : String(i + 1).padStart(2, "0"), "num"),
        info(name, sub),
        b,
      ),
    );
  });
  if (state.records.length) {
    heading(
      "最近操作",
      "",
      btn("全部记录", () => go("history")),
    );
    records(state.records.slice(0, 3), panel());
  }
}
function lesson() {
  show("第 12 关 · 分发与撤销");
  for (const [i, s] of [
    "从示例来源选择 meeting-notes，加入技能库。",
    "创建“日常”套装，选择 Codex 与 Claude Code，再加入示例 Skill。",
    state.windows ? "保存预填的练习项目目录，预览并确认安装。首次应新增两条目录联接。" : "保存预填的练习项目目录，预览并确认安装。首次应新增两条软链接。",
    "关闭详情，到项目中检查套装。刷新页面，从操作记录重新核验。",
    "撤销这次安装，检查两个安装位置已移除、来源仍在。仅分享脱敏结果。",
  ].entries())
    content.append(box("row", node("span", i + 1, "num"), info(s)));
  content.append(actions(btn("知道了", () => modal.close(), "primary")));
}
const browse = libraryDefaults();
const localPath = (path) =>
  (path.startsWith(state.catalog.home + "/") || path.startsWith(state.catalog.home + "\\"))
    ? "~" + path.slice(state.catalog.home.length)
    : path;
const originName = (s) =>
  ({
    local: "本地添加",
    github: s.listing?.startsWith("https://skills.sh/")
      ? "skills.sh · GitHub"
      : "GitHub 快照",
    tencent: "腾讯 SkillHub",
    plugin: "插件缓存",
    unregistered: "本机发现",
  })[s.origin];
const methodName = (e) =>
  ({
    hub: "Skill Hub",
    plugin: "插件缓存",
    "skills-lock": "skills 锁文件线索",
    unknown: "未确认安装方式",
  })[e.method] || "未确认安装方式";
const kindName = (e) =>
  e.kind === "symlink"
    ? (e.junction ? "目录联接" : "软链接")
    : e.linked_file
      ? "主文件为链接"
      : "直接使用真源";
const changeName = (v) =>
  ({
    same: "与记录一致",
    content: "文件有变化",
    version: "声明有变化",
    unknown: "暂无比较记录",
  })[v.change];
const where = (s) => {
  const global = s.entries.some((e) => e.scope === "global"),
    project = s.entries.some((e) => e.scope === "project");
  return global ? (project ? "both" : "global") : project ? "project" : "none";
};
// Use the complete project root as the key. Two checkouts may share a name.
function installationGroups(s, projectFilter = "") {
  const groups = new Map();
  for (const e of s.entries) {
    const project = e.scope === "project" ? e.project : "";
    if (projectFilter && project && project !== projectFilter) continue;
    if (!groups.has(project)) groups.set(project, new Map());
    const agents = groups.get(project);
    if (!agents.has(e.agent)) agents.set(e.agent, []);
    agents.get(e.agent).push(e);
  }
  return groups;
}

function projectInstallations(items) {
  const projects = new Map();
  for (const item of items) {
    for (const [project, groups] of installationGroups(item)) {
      if (!project) continue;
      if (!projects.has(project))
        projects.set(project, { items: [], agents: new Set(), paths: 0 });
      const found = projects.get(project);
      found.items.push(item);
      for (const [key, entries] of groups) {
        found.agents.add(key);
        found.paths += entries.length;
      }
    }
  }
  return projects;
}

function projectFolders(data) {
  const { items, coverage, home } = data.catalog;
  const installed = projectInstallations(items);
  const folders = new Map();
  function add(path, managed = null) {
    if (!path || path === home || folders.has(path)) return;
    folders.set(path, {
      path,
      managed,
      installed: installed.get(path) || {
        items: [],
        agents: new Set(),
        paths: 0,
      },
    });
  }
  for (const p of data.projects) add(p.path, p);
  for (const path of installed.keys()) add(path);
  for (const r of coverage) {
    if (
      r.status !== "unavailable" &&
      !data.inactive_projects.some((p) => p.path === r.project)
    )
      add(r.project);
  }
  return folders;
}

function agentMatches(entry, selected) {
  return (
    !selected ||
    entry.agent === selected ||
    (entry.shared || []).includes(selected)
  );
}
function libraryDefaults() {
  return {
    q: "",
    scope: "all",
    agent: "",
    project: "",
    range: "",
    origin: "",
    kind: "",
    version: "",
    downloaded: false,
    changed: false,
    registry: "",
    favorite: false,
    tag: "",
    stars: "",
    stage: "",
    feeling: "",
    frequency: "",
    order: "",
    method: "",
    page: 0,
  };
}

function resetLibraryFilters(initial = {}) {
  Object.assign(browse, libraryDefaults(), initial);
}

// These choices require a detected installation. Source and version do not.
const installationKeys = ["project", "agent", "range", "kind", "method"];
function changeLibraryFilter(f, key, value) {
  f[key] = value;
  f.page = 0;
  if (key === "scope" && value === "none") {
    for (const name of installationKeys) f[name] = "";
  }
  if (key === "downloaded" && value && !downloadOrigins.includes(f.origin))
    f.origin = "";
  if (key === "origin" && value && !downloadOrigins.includes(value))
    f.downloaded = false;
  if (!value || !installationKeys.includes(key)) return;
  if (key === "range" && value === "global") f.project = "";
  if (key === "project" && f.range === "global") f.range = "";
  if (f.scope === "none") f.scope = "installed";
}

function entryMatches(e, f) {
  return (
    agentMatches(e, f.agent) &&
    (!f.project ||
      (f.project === "*" ? e.scope === "project" : e.project === f.project)) &&
    (!f.kind || f.kind === e.kind) &&
    (!f.method || f.method === e.method)
  );
}

function matchesScope(s, scope, filters = {}) {
  if (scope === "all") return true;
  if (scope === "none") return !s.entries.length;
  if (scope === "installed") return s.entries.length > 0;
  if (scope === "both") return where(s) === "both";
  return s.entries.some((e) => e.scope === scope && entryMatches(e, filters));
}

function libraryMatches(s, f) {
  if (!personalMatch(s, f)) return false;
  if (f.range && where(s) !== f.range) return false;
  if (f.origin && s.origin !== f.origin) return false;
  if (f.downloaded && !isDownload(s)) return false;
  if (f.registry && Boolean(s.key) !== (f.registry === "known")) return false;
  if (f.version && Boolean(s.version.value) !== (f.version === "declared"))
    return false;
  if (f.changed && !["content", "version"].includes(s.version.change))
    return false;

  // A match has to come from one installation. Never combine evidence from two projects.
  const q = (f.q || "").trim().toLowerCase();
  const matchText = (parts) => parts.join(" ").toLowerCase().includes(q);
  const itemMatch =
    !q ||
    matchText([
      s.name,
      ...noteTerms(s),
      ...s.keys,
      s.source,
      s.package,
      s.version.value,
      s.repository,
    ]);
  if (itemMatch && !f.agent && !f.project && !f.kind && !f.method) return true;
  return s.entries.some(
    (e) =>
      entryMatches(e, f) &&
      (itemMatch ||
        matchText([
          e.name,
          e.path,
          e.project,
          agent(e.agent),
          ...(e.shared || []).map(agent),
          methodName(e),
        ])),
  );
}

const shortName = (path) => path.split(/[\\/]/).pop();
function projectLabels(paths) {
  const names = paths.map(shortName);
  return names.map((name, i) =>
    names.indexOf(name) === names.lastIndexOf(name) ? name : paths[i],
  );
}

const downloadOrigins = ["github", "tencent"];
function isDownload(s) {
  return s.available && downloadOrigins.includes(s.origin);
}

// Each row represents a source directory. Installation takes precedence over origin.
function skillGroups(items) {
  const groups = { installed: [], waiting: [] };
  for (const s of items) {
    if (s.entries.length) groups.installed.push(s);
    else groups.waiting.push(s);
  }
  return groups;
}

const skillRoutes = new Map([
  ["#installs", "global"],
  ["#projects", "project"],
  ["#installed", "installed"],
  ["#downloads", "none"],
]);
function skillView(hash, groups) {
  return (
    skillRoutes.get(hash) || (groups.installed.length ? "installed" : "none")
  );
}

function installationSummary(data) {
  const items = data.catalog.items;
  const globalItems = items.filter((s) => matchesScope(s, "global"));
  const projectCount = items.filter((s) => matchesScope(s, "project")).length;
  const both = items.filter((s) => where(s) === "both").length;
  const installedFolders = [],
    otherFolders = [];
  for (const folder of projectFolders(data).values()) {
    (folder.installed.items.length ? installedFolders : otherFolders).push(
      folder,
    );
  }
  return {
    total: globalItems.length + projectCount - both,
    globalItems,
    projectCount,
    both,
    installedFolders,
    otherFolders,
  };
}

function globalMatches(items, query, selectedAgent) {
  const q = query.trim().toLowerCase();
  return items.filter((s) =>
    s.entries.some(
      (e) =>
        e.scope === "global" &&
        agentMatches(e, selectedAgent) &&
        [
          s.name,
          s.source,
          e.path,
          e.agent,
          e.agent.replaceAll("-", " "),
          ...(e.shared || []),
        ]
          .join(" ")
          .toLowerCase()
          .includes(q),
    ),
  );
}

function copyPath(path, text) {
  const copy = btn(
    "复制路径",
    async () => {
      try {
        await navigator.clipboard.writeText(path);
        copy.textContent = "已复制路径";
      } catch {
        const r = document.createRange();
        r.selectNodeContents(text);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(r);
        copy.textContent = "路径已选中";
      }
    },
    "quiet",
  );
  copy.title = "仅复制路径文字，方便在文件管理器中查找。";
  copy.setAttribute("aria-live", "polite");
  return copy;
}
function pathCard(label, path) {
  const text = node("p", path, "path");
  const copy = copyPath(path, text);
  return box("pathcard", box("pathtext", node("small", label), text), copy);
}
// The dialog and the table always describe the same scan, even with a search filter.
function installationIssues(data) {
  const catalog = data.catalog,
    issues = [];
  for (const e of catalog.issues) {
    issues.push({
      code: e.status,
      name: e.name,
      path: e.path,
      kind:
        {
          invalid: "缺少 SKILL.md",
          broken: "断链",
          not_directory: "目标不是目录",
          outside: "超出范围",
          unreadable: "无法读取",
        }[e.status] || "路径异常",
      detail:
        agent(e.agent) +
        " · " +
        (e.project ? "项目安装 · " + shortName(e.project) : "全局安装"),
    });
  }
  for (const item of catalog.items.filter((s) => !s.available && s.key)) {
    issues.push({
      code: "source",
      kind: "原文件不可用",
      name: item.name,
      path: item.source,
      detail: "检查原文件是否被移动或删除。",
    });
  }
  for (const { name, sources } of catalog.collisions) {
    issues.push({
      code: "collision",
      kind: "同名不同来源",
      name,
      detail:
        "有 " + sources.length + " 份不同的原文件。请对照安装范围和版本。",
      path: sources.join("\n"),
    });
  }
  for (const p of data.inactive_projects) {
    issues.push({
      code: "project",
      reason: p.reason,
      kind: "项目不可用",
      name: p.name,
      path: p.path,
      detail: "原项目不存在或不适合作为安装目标。已保留记录。",
    });
  }
  // A missing project's child directories remain in coverage, not the issue count.
  const inactive = new Set(data.inactive_projects.map((p) => p.path));
  for (const range of catalog.coverage.filter(
    (r) => r.status === "unavailable" && !inactive.has(r.project),
  )) {
    issues.push({
      code: "folder",
      reason: range.reason,
      kind: "目录不可用",
      name: agent(range.agent),
      path: range.folder,
      detail: range.project
        ? "项目安装 · " + shortName(range.project)
        : "全局安装",
    });
  }
  for (const detail of catalog.observation_warnings)
    issues.push({
      code: "observation",
      kind: "调用记录不可读",
      name: "Agent",
      detail,
      path: "",
    });
  return issues;
}
function libraryReport() {
  const { items, coverage, checked_at } = state.catalog;
  const entries = items.flatMap((s) =>
    s.entries.map((e) => ({
      name: e.name,
      path: e.path,
      scope: e.scope,
      agent: e.agent,
      source: s.source,
      kind: kindName(e),
      profiles: [],
      evidence: e.evidence,
    })),
  );
  const ranges = coverage.map((r) => ({
    path: r.folder,
    scope: r.scope,
    agent: r.agent,
    count: entries.filter(
      (e) => e.path.slice(0, e.path.lastIndexOf("/")) === r.folder,
    ).length,
    error: r.status === "unavailable" ? "无法读取" : null,
    status: r.status,
  }));
  return {
    schema: 1,
    id: crypto.randomUUID(),
    mode: state.practice ? "practice" : "local",
    time: checked_at,
    status:
      ranges.some((r) => r.error) || state.inactive_projects.length
        ? "partial"
        : "complete",
    assets: items.map((s) => ({
      name: s.name,
      source: s.source,
      keys: s.keys,
      version: s.version.value,
    })),
    entries,
    issues: installationIssues(state),
    ranges,
    plugins: [],
    limitations: ["仅含技能库本次检查的目录，未主动执行 Skill。"],
  };
}
function reportKey() {
  return state.practice ? storeKey + ".practice" : storeKey;
}
function historyView() {
  show("历史报告", true);
  content.append(actions(btn("返回安装检查", viewCoverage, "quiet")));
  try {
    const reports = historyData(reportKey());
    if (!reports.length)
      content.append(tip("此浏览器和服务地址下没有已保存的报告。"));
    for (const r of reports) {
      const label =
        { demo: "演示", practice: "练习", local: "本机" }[r.mode] || "历史";
      content.append(
        box(
          "row",
          info(
            label + " · " + time(r.time),
            r.assets.length +
              " 份来源 · " +
              r.entries.length +
              " 个安装位置 · " +
              r.issues.length +
              " 条安装记录与提示",
          ),
          btn("查看报告", () => savedView(r), "mini"),
        ),
      );
    }
  } catch {
    content.append(tip("无法读取当前浏览器的历史报告。", true));
  }
}
function savedView(r) {
  show("已保存的报告", true);
  content.append(
    actions(btn("返回历史报告", historyView, "quiet")),
    tip(time(r.time) + " · 保存时的快照，不代表当前安装情况。"),
  );
  for (const [title, rows, describe] of [
    [
      "安装故障与提示",
      r.issues,
      (x) => info(x.kind + " · " + x.name, x.detail, x.path),
    ],
    [
      "安装路径",
      r.entries,
      (x) =>
        info(
          agent(x.agent) + " · " + x.name,
          [
            x.scope === "project" ? "项目安装" : "全局安装",
            x.kind,
            x.evidence?.label || "调用未验证",
          ].join(" · "),
          x.path + (x.source ? "\n→ " + x.source : ""),
        ),
    ],
    ["原文件目录", r.assets, (x) => info(x.name, x.version || "", x.source)],
    [
      "检测范围",
      r.ranges,
      (x) => info(agent(x.agent), x.error || x.count + " 个安装位置", x.path),
    ],
    [
      "插件",
      r.plugins,
      (x) => info(x.name, x.plugin + " · " + x.version, x.path),
    ],
  ]) {
    if (!rows.length) continue;
    const d = node("details", null, "linkLedger");
    d.append(node("summary", title + " · " + rows.length));
    for (const x of rows) d.append(box("row", describe(x)));
    content.append(d);
  }
}
function exportView(r) {
  show("脱敏预览", true);
  const text = JSON.stringify(redacted(r), null, 2);
  content.append(
    tip(
      "本次检查覆盖整个技能库。名称、路径和 Agent 已替换为别名，下载前请核对。",
    ),
    node("pre", text, "reportJSON"),
    box(
      "decisionBar",
      btn("返回安装检查", viewCoverage),
      btn(
        "下载 JSON",
        () => {
          const a = node("a"),
            url = URL.createObjectURL(
              new Blob([text], { type: "application/json" }),
            );
          a.href = url;
          a.download = "skillhub-" + r.mode + "-" + r.id + ".json";
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        },
        "primary",
      ),
    ),
  );
}
function saveView(r) {
  show("保存报告到当前浏览器");
  content.append(
    tip(
      "快照包含原始名称和完整路径。仅在本浏览器的当前服务地址查看。需要分享时请用脱敏导出。",
    ),
    actions(
      btn("返回安装检查", viewCoverage),
      btn(
        "确认保存",
        () => {
          try {
            saveReport(r, reportKey());
            historyView();
          } catch {
            error(new Error("未保存。请检查浏览器存储权限与剩余空间。"));
          }
        },
        "primary",
      ),
    ),
  );
}
// Reading the scan is sufficient. This view never creates plans or changes links.
// A shared source does not by itself make any installation redundant.
const projectOverlaps = (s) =>
  s.entries.filter((e) => e.scope === "project" && e.overlap);
const needsDecision = (e) =>
  e.scope === "project" &&
  e.kind === "symlink" &&
  e.overlap?.reason === "check";
function overlapCounts(entries) {
  const pending = entries.filter(needsDecision).length;
  const fixed = entries.length - pending;
  return [
    fixed && "保留 " + fixed + " 个项目位置",
    pending && pending + " 条项目软链接待确认",
  ]
    .filter(Boolean)
    .join(" · ");
}
function selectedOverlaps(s, project, agentKey) {
  return projectOverlaps(s).filter(
    (e) =>
      (!project || project === "*" || e.project === project) &&
      (!agentKey || e.agent === agentKey),
  );
}
function reviewBadge(s, project = "", agentKey = "", backToPaths = null) {
  const matches = selectedOverlaps(s, project, agentKey);
  if (!matches.length) return null;
  const b = btn(
    "检查安装重叠",
    () => reviewSkill(s, matches, null, backToPaths),
    "reviewBadge",
  );
  b.title =
    "同一 Agent 的全局与项目安装指向同一真源。" + overlapCounts(matches);
  return b;
}
function overlapListing(parent, items) {
  const total = node("strong", null, "reviewTotal");
  parent.append(
    total,
    node("p", "按 Skill 统计。多个 Agent 共用同一真源无需清理。", "marketNote"),
  );
  const query = input(parent, "筛选安装重叠", "搜索 Skill、Agent 或项目路径");
  query.type = "search";
  const list = box("overlapRows");
  function draw() {
    const term = query.value.trim().toLowerCase();
    list.replaceChildren();
    const positions = [];
    for (const s of items) {
      const matches = projectOverlaps(s).filter(
        (e) =>
          !term ||
          [s.name, s.source, e.name, agent(e.agent), e.path].some((v) =>
            v.toLowerCase().includes(term),
          ),
      );
      if (!matches.length) continue;
      positions.push(...matches);
      const agents = [...new Set(matches.map((e) => agent(e.agent)))].join(
        "、",
      );
      list.append(
        box(
          "row",
          info(
            s.name,
            agents + " · " + overlapCounts(matches),
            localPath(s.source),
          ),
          btn(
            "查看重叠位置",
            () =>
              reviewSkill(s, matches, () =>
                viewCoverage("overlap", query.value),
              ),
            "mini",
            "arrow",
          ),
        ),
      );
    }
    const count = list.childElementCount;
    total.textContent = count
      ? count + " 个 Skill 存在全局与项目重叠 · " + overlapCounts(positions)
      : "";
    if (!count) empty(list, "没有匹配的重叠安装", "换个关键词或清空搜索。");
  }
  parent.append(list);
  query.oninput = draw;
  draw();
  return query;
}
function overlapCause(e) {
  const { reason, dependents, profiles } = e.overlap;
  if (reason === "dependency")
    return (
      "另有 " + dependents.length + " 个安装位置依赖这条软链接，移除后会断链。"
    );
  if (reason === "original")
    return e.linked_file
      ? "这里存放技能目录，主文件是链接。请先核对实际原件。"
      : "这里存放真源。移除会丢失原文件，并使指向它的软链接失效。";
  if (reason === "bundle")
    return "套装“" + profiles.join("、") + "”仍需要这个位置。";
  if (reason === "managed")
    return e.method === "hub"
      ? "由 Skill Hub 安装。需要撤销时，先在“操作记录”核对这次安装还涉及哪些路径。"
      : "检测到安装工具记录。请先用原安装工具核对，避免破坏它管理的链接。";
  if (reason === "unverified" || (!needsDecision(e) && e.scope === "project"))
    return "无法确认真源或链接依赖，请保留现状。";
  if (e.scope === "global") return "供当前用户跨项目使用，本次保留。";
  return "需要在项目内独立使用或共享时请保留。";
}
function overlapTitle(s, matches = projectOverlaps(s)) {
  const pending = matches.filter(needsDecision).length;
  const agents = [...new Set(matches.map((e) => agent(e.agent)))].join("、");
  const heading = box(
    "overlapNote" + (pending ? "" : " keepAll"),
    box(
      "reviewTitle",
      node("strong", pending ? "只需核对项目软链接" : "全部保留，无需清理"),
      node("span", overlapCounts(matches)),
    ),
    node(
      "p",
      agents +
        " 在全局和项目中都有同名安装，共用一份真源。只需维护一份代码，无需为此清理。",
    ),
  );
  if (pending)
    heading.append(
      node(
        "p",
        "想精简安装时，只核对“待确认”的项目软链接。真源和全局安装都保留。",
        "keepHint",
      ),
    );
  const critical = matches.find((e) => e.overlap.reason === "dependency");
  if (critical)
    heading.append(
      node(
        "p",
        "请保留 " +
          shortName(critical.project) +
          " 的 " +
          agent(critical.agent) +
          " 项目软链接，另有 " +
          critical.overlap.dependents.length +
          " 个位置依赖它。",
        "keepHint",
      ),
    );
  return heading;
}
function decisionGuide(s, e) {
  const panel = node("details", null, "decisionGuide");
  panel.append(node("summary", "判断这条软链接是否需要保留"));
  const checks = [
    "已在这个项目中确认 " + agent(e.agent) + " 能从全局路径找到这份 Skill。",
    "项目成员、自动化任务和其他 Agent 都不依赖这条项目软链接。",
  ].map((text) => {
    const choice = node("input");
    choice.type = "checkbox";
    const label = node("label", null, "decisionCheck");
    label.append(choice, node("span", text));
    panel.append(label);
    return choice;
  });
  const status = node("p", null, "decisionResult");
  status.setAttribute("role", "status");
  const update = () => {
    const ready = checks.every((c) => c.checked);
    status.textContent = ready
      ? "可以考虑只移除上面这条项目软链接。保留真源和全局位置。此处未执行任何移除。"
      : "两项都确认前，请保留这条软链接。勾选只帮助判断，不会修改安装。";
    status.classList.toggle("ready", ready);
  };
  for (const check of checks) check.onchange = update;
  update();
  panel.append(status);
  if (!state.practice) {
    const result = node("small", null, "folderResult");
    result.setAttribute("role", "status");
    const reveal = submit(
      "打开链接所在文件夹",
      () => api("open-link-folder", { item: s.id, path: e.path, link: e.link }),
      () => {
        result.textContent =
          "请在打开的文件夹里核对名为“" + e.name + "”的软链接。";
      },
      "mini",
      "folder",
    );
    panel.append(reveal, result);
  }
  return panel;
}
function reviewRow(s, e, projectLabel) {
  const pending = needsDecision(e);
  const isGlobal = e.scope === "global";
  const kind =
    e.kind === "symlink" ? (e.junction ? "目录联接" : "软链接") : e.linked_file ? "实体目录" : "真源";
  const title = box(
    "reviewTitle",
    badge(pending ? "待确认" : "保留", pending ? "warn" : ""),
    node(
      "strong",
      isGlobal ? "全局 · " + kind : "项目 · " + projectLabel + " · " + kind,
    ),
  );
  const row = box("reviewRow" + (pending ? " needsDecision" : ""), title);
  if (e.path !== s.source || e.kind === "symlink")
    row.append(node("code", e.path, "realPath"));
  row.append(node("p", overlapCause(e)));
  if (e.overlap.dependents.length) {
    const refs = node("details", null, "reviewRefs");
    refs.append(node("summary", "查看依赖这条软链接的位置"));
    for (const index of e.overlap.dependents) {
      const ref = s.entries[index];
      refs.append(
        node("code", agent(ref.agent) + " · " + ref.path, "realPath"),
      );
    }
    row.append(refs);
  }
  if (pending) {
    if (e.shared?.length)
      row.append(
        node(
          "p",
          "共享目录也可能被 " + e.shared.map(agent).join("、") + " 读取。",
          "sharedReview",
        ),
      );
    row.append(decisionGuide(s, e));
  }
  return row;
}
function reviewSkill(
  s,
  matches = projectOverlaps(s),
  back = null,
  backToPaths = null,
) {
  show(s.name + " · 全局与项目安装重叠", true);
  const all = projectOverlaps(s);
  const peers = sameNameSources(s);
  content.append(overlapTitle(s, matches));
  const unaffected = [
    ...new Set(s.entries.filter((e) => !e.overlap).map((e) => agent(e.agent))),
  ].filter((name) => !all.some((e) => agent(e.agent) === name));
  const source = box(
    "reviewSource",
    node(
      "strong",
      s.source_state === "directory"
        ? "真源 · 保留原文件"
        : "原目录 · 保留并核对主文件",
    ),
    node("code", s.source, "realPath"),
    node(
      "p",
      (unaffected.length
        ? unaffected.join("、") + " 的安装没有重叠，保留即可。"
        : "多个 Agent 共用一份真源无需清理。") + "本页不会删除文件或软链接。",
    ),
  );
  if (peers.length) {
    source.append(
      btn(
        "另有 " + peers.length + " 个同名目录，单独对比",
        () => inspectPaths(s, true),
        "quiet mini",
      ),
    );
  }
  if (matches.length < all.length) {
    source.append(
      btn(
        "仅显示筛选结果 · 查看此 Skill 的全部重叠",
        () => reviewSkill(s, all, back, backToPaths),
        "quiet mini",
      ),
    );
  }
  content.append(source);
  const roots = [...new Set(matches.map((e) => e.project))];
  const labels = projectLabels(roots);
  // Each group shares exactly the same global matches from the scan. Aliases stay separate.
  const groups = new Map();
  for (const e of matches) {
    const key = e.overlap.other[0];
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(e);
  }
  for (const rows of groups.values()) {
    const first = rows[0];
    const globals = first.overlap.other.map((i) => s.entries[i]);
    const group = box(
      "reviewGroup",
      node("h3", agent(first.agent) + " · " + first.name),
    );
    for (const g of globals) group.append(reviewRow(s, g));
    rows.sort(
      (a, b) =>
        Number(b.overlap.reason === "dependency") -
        Number(a.overlap.reason === "dependency"),
    );
    for (const e of rows)
      group.append(
        reviewRow(s, e, localPath(labels[roots.indexOf(e.project)])),
      );
    content.append(group);
  }
  content.append(
    box(
      "decisionBar",
      back && btn("返回重叠清单", back),
      backToPaths
        ? btn("返回路径", backToPaths)
        : btn("查看全部路径", () => inspectPaths(s)),
      btn("保持现状并关闭", () => modal.close(), "primary"),
    ),
  );
}
function overlapNotice(s, filters) {
  if (!projectOverlaps(s).length)
    return node(
      "p",
      "全局和项目使用的 Agent 或安装名不同，可以分别保留。",
      "marketNote",
    );
  const matches = selectedOverlaps(s, filters.project, filters.agent);
  if (!matches.length)
    return node(
      "p",
      "当前筛选的项目和 Agent 没有重叠。下方列出这份 Skill 的全部安装路径。",
      "marketNote",
    );
  return overlapTitle(s, matches);
}

function viewCoverage(start = "", term = "", securityKey = "") {
  show("安装检查", true);
  const signal = dialogLife.signal;
  const r = libraryReport();
  const model = alertModel(state, r.issues);
  content.append(
    node(
      "p",
      "全库 · " +
        time(r.time) +
        "　" +
        r.assets.length +
        " 份来源 · " +
        r.entries.length +
        " 个安装位置 · " +
        model.links +
        (state.windows ? " 条已识别目录链接" : " 条已识别软链接"),
      "helpLine",
    ),
    node(
      "p",
      "按类别查看故障和提示。安装重叠、同名和断链均不代表存在安全风险。",
      "helpLine",
    ),
  );
  const views = [
    ["alerts", "分类告警"],
    ["ranges", "检测范围"],
    ["reports", "报告"],
  ];
  const tabs = box("scopeTabs checkTabs"),
    panel = box("checkBody");
  function select(key) {
    [...tabs.children].forEach((button, i) =>
      button.setAttribute("aria-pressed", String(views[i][0] === key)),
    );
    panel.replaceChildren();
    if (key === "alerts")
      renderAlerts(
        panel,
        alertModel(state, r.issues),
        start,
        term,
        signal,
        securityKey,
      );
    if (key === "ranges") {
      panel.append(
        tip(
          state.practice
            ? "练习只检查独立示例。"
            : "当前用户的全局目录、启动目录、已添加的项目和常用目录中发现的项目。应用内管理的技能不计入安装。",
        ),
      );
      if (!state.practice) panel.append(projectScopeNote());
      for (const x of state.catalog.coverage)
        panel.append(
          box(
            "row",
            info(
              (x.scope === "global"
                ? "全局安装"
                : "项目安装 · " + shortName(x.project)) +
                " · " +
                agent(x.agent),
              x.status === "ok"
                ? "已检查"
                : x.status === "absent"
                  ? "目录未建立"
                  : "目录不可用",
              x.folder,
            ),
          ),
        );
    }
    if (key === "reports") {
      panel.append(
        node(
          "p",
          "保存本次安装路径检查，或导出脱敏报告。此报告不包含安全体检结果。",
          "helpLine",
        ),
        actions(
          btn("脱敏导出", () => exportView(r), "primary"),
          btn("保存报告", () => saveView(r)),
          btn("历史报告", historyView),
        ),
      );
    }
  }
  for (const [key, label] of views) tabs.append(btn(label, () => select(key)));
  content.append(tabs, panel);
  select("alerts");
}
function observedLabel(e) {
  return e.evidence?.label === "宿主已识别"
    ? "已识别，调用未验证"
    : e.evidence?.label || "调用未验证";
}
// These are file-system relationships. Shared readers and runtime receipts stay separate.
function sourceFacts(s) {
  const valid = s.available && s.source_state !== "linked-file";
  const direct = valid ? s.entries.filter((e) => e.kind === "directory") : [];
  const links = s.entries.filter((e) => e.kind === "symlink");
  const owners = direct.map(
    (e) =>
      agent(e.agent) +
      (e.project ? " · 项目 " + shortName(e.project) : " · 全局"),
  );
  const readers = [...new Set(links.map((e) => agent(e.agent)))];
  return { valid, owners, links, readers };
}
function sameNameSources(s) {
  return state.catalog.items.filter(
    (item) =>
      item.source !== s.source &&
      item.name.toLowerCase() === s.name.toLowerCase(),
  );
}
function accessTag(s, entries) {
  const link = entries[0].kind === "symlink";
  const label = link
    ? (entries.every(e => e.junction) ? "目录联接" : entries.some(e => e.junction) ? "目录链接" : "软链接") + (entries.length > 1 ? " × " + entries.length : "")
    : s.source_state === "linked-file"
      ? "主文件为链接"
      : "直接使用真源";
  return node(
    "span",
    label,
    "accessTag " +
      (link
        ? "via"
        : s.source_state === "linked-file"
          ? "uncertain"
          : "direct"),
  );
}
function sourceIdentity(s) {
  const { valid, owners } = sourceFacts(s);
  const location = owners.length
    ? owners.join("、")
    : s.entries.length
      ? "独立目录"
      : "本地目录";
  const label = valid ? "真源" : s.available ? "主文件为链接" : "路径不可用";
  return box(
    "sourceIdentity",
    node("span", label, "accessTag " + (valid ? "direct" : "uncertain")),
    valid && node("span", location),
  );
}
function sourceRelations(s, summary) {
  const { valid, owners, links, readers } = sourceFacts(s);
  const peers = sameNameSources(s);
  if (valid && s.entries.length) {
    summary.append(
      box(
        "sourceRelation",
        node("span", "直接使用真源"),
        node("strong", owners.join("、") || "未检测到 · 原件在独立目录"),
      ),
      box(
        "sourceRelation",
        node("span", state.windows ? "通过目录联接或软链接" : "通过软链接"),
        node(
          "strong",
          links.length
            ? readers.join("、") + " · 共 " + links.length + " 条"
            : "无",
        ),
      ),
    );
  }
  if (s.source_state === "linked-file")
    summary.append(
      node(
        "p",
        "此目录中的 SKILL.md 本身是软链接，请先核对原文件。",
        "warntext",
      ),
    );
  if (peers.length) {
    const more = node("details", null, "peerSources");
    more.append(
      node("summary", "另有 " + peers.length + " 个同名目录，单独对比"),
      node(
        "p",
        "这些目录各有原件，修改一处可能不会同步到另一处。这里只比较 SKILL.md 和可用的 skill.contract.yaml，未比较脚本及其他文件。",
      ),
    );
    for (const peer of peers) {
      const path = node("code", peer.source, "realPath");
      const a = s.version?.digest,
        b = peer.version?.digest;
      const label =
        !a || !b
          ? "缺少可比较的文件"
          : a === b
            ? "已检查文件相同"
            : "已检查文件不同";
      more.append(
        node(
          "strong",
          label + (peer.version?.value ? " · 版本 " + peer.version.value : ""),
        ),
        box("linkLine", path, copyPath(peer.source, path)),
      );
    }
    summary.append(more);
  }
}
function linkSummary(s, entries, line) {
  const direct = entries.filter((e) => e.kind === "directory");
  const linked = entries.filter((e) => e.kind === "symlink");
  if (direct.length) line.append(accessTag(s, direct));
  if (linked.length) line.append(accessTag(s, linked));
}
function linkInstallNote() {
  return node(
    "p",
    state.windows
      ? "Windows 使用目录联接，共用上方真源。请选可写的本地 NTFS 目录，无需管理员权限。"
      : "只在所选目录创建指向上方真源的软链接，不复制或移动原文件。",
    "linkInstallNote",
  );
}

function openSourceAction(s) {
  const open = btn(
    "打开目录",
    () =>
      run(
        open,
        () => api("open-folder", { item: s.id }),
        () => {
          result.textContent = state.finder
            ? "已在访达中打开"
            : "已请求打开目录";
        },
      ),
    "sourceOpen",
    "folder",
  );
  open.title = state.finder ? "在访达中打开原文件目录" : "在文件管理器中打开";
  open.disabled = !s.available || s.source_state === "linked-file";
  const result = node("small", null, "openResult");
  result.setAttribute("role", "status");
  return { open, result };
}
function sourcePanel(s) {
  const wrap = box("sourcePanel");
  const { open, result } = openSourceAction(s);
  const path = node("code", s.source, "realPath");
  wrap.append(
    box(
      "lineHeading",
      node(
        "h3",
        !s.available
          ? "原文件不可用"
          : s.source_state === "linked-file"
            ? "本地目录"
            : "真源（原文件目录）",
      ),
      box("inlineTools", copyPath(s.source, path), open),
    ),
    path,
  );
  sourceRelations(s, wrap);
  if (!s.available)
    wrap.append(node("p", "原目录不可用，请检查文件是否已移动。", "warntext"));
  if (s.origin === "plugin") wrap.append(node("p", "此目录由插件管理。"));
  if (s.listing)
    wrap.append(
      box(
        "marketOrigin",
        node("span", originName(s)),
        marketLink(s.listing, s.listing),
      ),
    );
  wrap.append(result);
  return wrap;
}

function studySkill(
  item,
  project = null,
  {
    downloaded = false,
    version = false,
    tab = "",
    agentKey = "",
    audit = false,
    back = null,
    backLabel = "返回路径",
  } = {},
) {
  show(item.name, true);
  if (downloaded)
    content.append(
      node("p", "已下载到技能库，可离线阅读。未新增安装。", "downloadedNote"),
    );
  mountStudy(item, {
    initial: version
      ? "versions"
      : audit
        ? "guide"
        : !state.practice && ["notes", "activity"].includes(tab)
          ? tab
          : "folder",
    audit,
    folder: () => api("read-skill", { item: item.id, folder: true }),
    open: openSourceAction(item),
    signal: dialogLife.signal,
  });
  content.append(
    box(
      "decisionBar",
      back ? btn(backLabel, back) : btn("关闭阅读", () => modal.close()),
      installManager(item, { project, agent: agentKey }),
    ),
  );
}

function targetProject(project) {
  return state.project_choices.includes(project) ? project : null;
}

// This picker only routes to existing dialogs. Choosing a target still requires a preview.
function installManager(s, filters = {}, back = null) {
  const trigger = btn("安装管理", open, "mini manageButton");
  trigger.append(icon("chevron"));
  trigger.setAttribute("aria-haspopup", "dialog");

  function open() {
    const installed = s.entries.length > 0;
    const target = targetProject(filters.project);
    const picker = node("dialog", null, "installManager");
    const title = node("h2", "安装管理");
    title.id = "installManagerTitle";
    picker.setAttribute("aria-labelledby", title.id);
    const close = btn("", () => picker.close(), "quiet", "close");
    close.setAttribute("aria-label", "关闭安装管理");
    const skill = box(
      "managerSkill",
      node("strong", s.name),
      badge(installed ? "已安装" : "未安装", installed ? "" : "dim"),
    );
    skill.id = "managerSkill";
    picker.setAttribute("aria-describedby", skill.id);
    picker.append(box("heading", title, close), skill);
    if (sameNameSources(s).length)
      picker.append(node("code", localPath(s.source), "managerSource"));
    const choices = box("managerChoices");
    picker.append(choices);

    function add(
      button,
      symbol,
      hint,
      label = button.getAttribute("aria-label") || button.textContent,
    ) {
      button.className = "managerOption";
      button.setAttribute("aria-label", label);
      button.setAttribute("aria-description", hint);
      button.replaceChildren(
        box("managerIcon", icon(symbol)),
        box("managerText", node("strong", label), node("small", hint)),
        icon("arrow"),
      );
      // Dismiss first so the destination opens over the correct parent.
      button.addEventListener("click", () => picker.close(), { capture: true });
      choices.append(button);
    }
    if (installed && !back)
      add(
        btn("查看路径", () => inspectPaths(s, false, filters)),
        "folder",
        "查看真源目录和各 Agent 的安装路径",
      );
    const install = singleButton(s, target, "project", installed, back);
    if (install.disabled)
      add(
        install,
        "install",
        s.origin === "plugin" ? "请在对应插件中管理" : "请先检查原文件目录",
      );
    else
      add(
        install,
        "install",
        state.windows ? "选择全局或项目，仅建目录联接" : "选择全局或项目，仅建软链接",
        installed ? "安装到其他位置" : "安装到 Agent 目录",
      );
    const join = joinButton(s, "mini", back);
    add(
      join,
      "box",
      s.manageable ? "加入套装清单，不改变已有安装" : join.title,
    );
    const review =
      installed && reviewBadge(s, filters.project, filters.agent, back);
    if (review) add(review, "scan", "核对全局和项目重叠，不删除文件");
    picker.addEventListener("click", (event) => {
      if (event.target !== picker) return;
      const rect = picker.getBoundingClientRect();
      if (
        event.clientX < rect.left ||
        event.clientX > rect.right ||
        event.clientY < rect.top ||
        event.clientY > rect.bottom
      )
        picker.close();
    });
    picker.onclose = () => picker.remove();
    document.body.append(picker);
    picker.showModal();
  }
  return trigger;
}

function skillActions(s, filters = {}, back = null) {
  const target = targetProject(filters.project);
  const openTab = (tab) =>
    studySkill(s, target, { tab, back, agentKey: filters.agent });
  return box(
    back ? "decisionBar pathActions" : "rowTools",
    s.available && btn("查看与学习", () => openTab("folder"), "primary mini"),
    installManager(s, filters, back),
    healthButton(
      { item: s, installProject: target, agentKey: filters.agent, back },
      "健康体检",
      "mini healthAction",
    ),
    !state.practice &&
      btn("使用统计", () => openTab("activity"), "mini usageAction", "clock"),
    !state.practice &&
      btn("我的笔记", () => openTab("notes"), "mini notesAction", "note"),
  );
}

function inspectPaths(s, compare = false, filters = {}) {
  show(s.name, true);
  const groups = installationGroups(s);
  const repeated = s.link_groups.some((g) => g.positions.length > 1);
  const summary = {
    both: "全局和项目都已安装",
    global: "仅全局安装",
    project: "仅项目安装",
    none: "未检测到安装",
  }[where(s)];
  const panel = sourcePanel(s);
  const peers = panel.querySelector(".peerSources");
  if (compare && peers) peers.open = true;
  content.append(panel);
  const membership = myBundles()
    .filter((p) => hasMember(p, s))
    .map((p) => p.name);
  if (membership.length)
    content.append(
      node("p", "已加入套装 · " + membership.join("、"), "marketNote"),
    );
  const heading = box("lineHeading linkTitle", node("h3", summary));
  content.append(heading);
  if (repeated)
    content.append(
      node(
        "p",
        "同一 Agent 在同一安装范围有多个目录链接，都指向这份真源。可逐条核对路径。",
        "helpLine",
      ),
    );
  else if (!groups.size)
    content.append(
      node(
        "p",
        isDownload(s)
          ? "已下载到本机。当前检查范围内没有发现安装路径，仍可离线阅读。"
          : "本机已有原文件，当前检查范围内没有发现安装路径。其他目录可在“我的技能 → 已安装 → 项目安装”中添加。",
        "helpLine",
      ),
    );
  if (where(s) === "both") content.append(overlapNotice(s, filters));
  const ledger = node("details", null, "linkLedger");
  ledger.append(node("summary", groups.size ? "安装方式与记录" : "来源记录"));
  if (s.origin === "tencent")
    ledger.append(node("p", "腾讯 SkillHub · " + s.repository));
  if (s.repository && s.origin === "github")
    ledger.append(node("p", "GitHub · " + s.repository + " / " + s.folder));
  if (s.keys.length)
    ledger.append(node("p", "登记名称 · " + s.keys.join("、")));
  const records = new Set();
  for (const [project, agents] of groups) {
    const scope = project ? "项目安装" : "全局安装";
    const section = box(
      "linkGroup" + (project ? " forProject" : ""),
      node("h4", scope),
    );
    if (project) {
      const root = node("code", project, "realPath");
      section.append(
        box(
          "projectRoot",
          node("strong", shortName(project)),
          box("linkLine", root, copyPath(project, root)),
        ),
      );
    } else {
      section.append(node("strong", "当前用户 · 跨项目使用", "scopeHint"));
    }
    for (const [key, entries] of agents) {
      const group = box("agentGroup");
      const title = box("agentHeading", node("strong", agent(key)));
      linkSummary(s, entries, title);
      const anyRecord = entries.some((e) => e.evidence);
      if (!anyRecord) title.append(node("small", "调用未验证", "hostState"));
      group.append(title);
      const sharing = sharedLabel(entries);
      if (sharing) group.append(node("small", sharing, "hostState"));
      for (const e of entries) {
        if (e.kind === "symlink") {
          const path = node("code", e.path, "realPath");
          group.append(box("linkLine", path, copyPath(e.path, path)));
          if (e.via_link)
            group.append(
              node("small", "经另一条链接转到真源 · " + e.link, "linkHop"),
            );
        }
        if (anyRecord)
          group.append(
            node(
              "small",
              observedLabel(e) +
                (e.evidence ? " · " + time(e.evidence.time) : ""),
              "hostState",
            ),
          );
        const rec = state.records.find((r) => r.id === e.record_id);
        const note = box(
          "evidenceLine",
          info(
            [scope, project && shortName(project), agent(key), kindName(e)]
              .filter(Boolean)
              .join(" · "),
            [methodName(e), e.repository, e.installed && time(e.installed)]
              .filter(Boolean)
              .join(" · "),
            localPath(e.path),
          ),
        );
        if (rec && !records.has(rec.id)) {
          records.add(rec.id);
          note.append(btn("核验与撤销", () => recordDialog(rec), "mini"));
        }
        ledger.append(note);
      }
      section.append(group);
    }
    content.append(section);
  }
  if (ledger.childElementCount > 1) content.append(ledger);
  // Preserve the user's place even when the ledger is long. Only read-only or
  // unconfirmed actions return here. A confirmed change reloads the catalog.
  let scroll = 0,
    expanded = [],
    focusIndex = -1;
  const footer = skillActions(s, filters, () => {
    inspectPaths(s, false, filters);
    content.querySelectorAll("details").forEach((el, i) => {
      el.open = !!expanded[i];
    });
    content
      .querySelectorAll(".pathActions button")
      [focusIndex]?.focus({ preventScroll: true });
    modal.scrollTop = scroll;
  });
  footer.addEventListener(
    "click",
    (event) => {
      scroll = modal.scrollTop;
      expanded = [...content.querySelectorAll("details")].map((el) => el.open);
      focusIndex = [...footer.querySelectorAll("button")].indexOf(
        event.target.closest("button"),
      );
    },
    true,
  );
  content.append(footer);
}
function versionShortcut(s, project, agentKey = "") {
  const v = s.version;
  const target = targetProject(project);
  const shortcut = btn(
    v.value ? "v" + v.value.replace(/^v/i, "") : "未声明版本",
    () => studySkill(s, target, { version: true, agentKey }),
    "versionButton",
  );
  shortcut.title = "查看与学习 · 版本记录 · " + changeName(v);
  return shortcut;
}

function versionPanel(s) {
  const panel = box("studyVersions");
  const v = s.version;
  const summary = box("versionSummary");
  const status = node("p", "", "versionSaved");
  status.setAttribute("role", "status");
  const records = box("versionRecords");
  function paint() {
    const remember = submit(
      "记录当前版本",
      () => api("remember", { item: s.id, digest: v.digest }),
      ({ baseline }) => {
        // Saving a comparison point must not replace the reader or its open file.
        v.previous = baseline;
        v.change = "same";
        v.records = [baseline, ...(v.records || [])].slice(0, 5);
        paint();
        status.textContent = "已保存当前版本和内容摘要，原文件保持不变。";
        if (page.querySelector(".locTable")) render();
      },
    );
    remember.disabled = !v.digest || v.change === "same";
    const details = info(
      "当前版本　" + (!s.available ? "原件不可用" : v.value || "未声明"),
      !v.digest
        ? "暂时无法读取完整版本信息"
        : v.file
          ? "声明文件　" + v.file
          : "未找到可用的版本字段",
    );
    const changes = box(
      "versionChange",
      badge(
        changeName(v),
        ["version", "content"].includes(v.change)
          ? "warn"
          : v.previous
            ? ""
            : "dim",
      ),
    );
    if (v.previous && v.change !== "same")
      changes.append(
        node(
          "small",
          "上次记录　" +
            (v.previous.value || "未声明") +
            " · " +
            time(v.previous.time),
        ),
      );
    details.append(changes);
    summary.replaceChildren(details, remember);
    records.replaceChildren(node("h3", "最近保存的版本"));
    if (!v.records?.length)
      records.append(
        node(
          "p",
          v.digest
            ? "还没有记录。点“记录当前版本”保存一份比较基准，之后刷新技能库就能看到变化。"
            : "还没有保存过版本。",
          "versionNote",
        ),
      );
    for (const r of v.records || []) {
      records.append(
        box(
          "row",
          info(r.value || "未声明版本", time(r.time)),
          badge(r.digest === v.digest ? "与当前一致" : "历史记录", "dim"),
        ),
      );
    }
  }
  paint();
  panel.append(summary, status);
  if (v.other)
    panel.append(
      tip(
        "两份文件的版本声明不同。skill.contract.yaml 声明为 " + v.other + "。",
        true,
      ),
    );
  panel.append(
    node(
      "p",
      "只对比 SKILL.md 和 skill.contract.yaml 的版本声明与内容，不包含脚本和素材。",
      "versionNote",
    ),
    records,
  );
  if (!s.available) return panel;
  const more = box("versions");
  more.setAttribute("role", "status");
  const compare = actions(
    submit(
      "查看本地 Git 历史",
      () => api("version-history", { item: s.id }),
      (data) => {
        more.replaceChildren(node("h3", "本地最近三次文件提交"));
        if (!data.history.length)
          more.append(node("p", "未找到可读的本地提交历史。"));
        for (const h of data.history)
          more.append(
            box(
              "row",
              info(h.value || "未声明版本", h.date + " · " + h.commit),
              badge(
                h.digest && h.digest === v.digest ? "与当前一致" : "历史提交",
                "dim",
              ),
            ),
          );
      },
      "mini",
    ),
  );
  panel.append(compare);
  if (s.origin === "github" || s.origin === "tencent") {
    compare.append(
      submit(
        s.origin === "tencent" ? "检查腾讯 SkillHub 版本" : "检查 GitHub 版本",
        () => api("upstream", { item: s.id }),
        ({ remote }) => {
          const message =
            !v.digest || !remote.digest
              ? "无法比较"
              : remote.digest === v.digest
                ? "两份文件一致"
                : "上游文件与本机不同";
          more.replaceChildren(
            tip("上游版本 " + (remote.value || "未声明") + " · " + message),
          );
        },
        "mini",
      ),
    );
    panel.append(
      node(
        "p",
        "点击检查后才会联网对比 " +
          s.repository +
          " 的上游文件，不会更新本地内容。",
        "versionNote",
      ),
    );
  } else
    panel.append(
      node("p", "没有可供对比的公开来源，只显示本机记录。", "versionNote"),
    );
  panel.append(more);
  return panel;
}

function singleButton(
  s,
  project,
  scope = "project",
  another = !!s.entries.length && !project,
  back = null,
) {
  const b = btn(
    another ? "安装到其他位置" : "安装到…",
    () =>
      s.key
        ? singleDialog(s, project, scope, [], back)
        : adopt(s, project, scope, null, back, "返回路径"),
    another ? "mini" : "primary mini",
  );
  if (another && s.manageable && (s.key || !state.practice)) {
    b.classList.add("linkInstall");
    b.setAttribute("aria-label", "安装到其他位置");
    b.setAttribute("aria-description", state.windows ? "仅建目录联接，不复制原文件" : "仅建软链接，不复制原文件");
    b.append(node("small", state.windows ? "仅建目录联接" : "仅建软链接"));
  }
  if (!s.manageable || (!s.key && state.practice)) {
    b.textContent = s.origin === "plugin" ? "插件管理" : "不可安装";
    b.disabled = true;
  }
  return b;
}
function adopt(
  s,
  project,
  scope,
  after = null,
  back = null,
  backLabel = "返回选择",
) {
  show(after ? "加入套装前保存目录" : "安装前保存本地目录");
  content.append(
    pathCard("真源（原文件目录）", s.source),
    tip(
      after
        ? "这是从 Agent 目录发现的 Skill。先记住原文件目录，下一步再加入套装。保存后即使取消加入也会保留目录，不会移动或安装文件。"
        : "这是在本机检测到的 Skill。先保存来源，保留已有安装。下一步选择 Agent，只创建指向真源的链接。",
    ),
  );
  const key = input(content, "Skill 名称", "", s.name);
  content.append(
    actions(
      back && btn(backLabel, back),
      submit(
        after ? "保存目录并继续" : "保存目录并选择安装位置",
        () => api("adopt", { item: s.id, key: key.value.trim() }),
        () => {
          if (after)
            return reload().then(() => {
              if (!modal.open) return;
              const item = state.catalog.items.find(
                (x) => x.id === s.id && x.source === s.source && x.key,
              );
              if (!item) throw Error("来源发生变化，请刷新后重新选择。");
              after(item);
            });
          finish("library", "已保存来源。确认安装后才创建链接。", () => {
            const item = state.catalog.items.find(
              (x) => x.id === s.id && x.source === s.source && x.key,
            );
            if (item) singleDialog(item, project, scope);
            else notice("来源发生变化，请刷新技能库后重新选择。", true);
          });
        },
      ),
    ),
  );
}
function selectOne(p, scope = "project") {
  show("选择要安装的 Skill");
  if (p)
    content.append(
      info(
        "项目安装 · " + shortName(p),
        "将为这个项目选择一份 Skill，预览后再确认。",
        p,
      ),
    );
  if (scope === "global")
    content.append(
      info("全局安装", "从我的技能选择文件，下一步选择 Agent 并预览。"),
    );
  if (!state.practice && scope !== "global")
    content.append(
      btn(
        "找新 Skill",
        () => {
          modal.close();
          openMarket(p);
        },
        "quiet",
        "find",
      ),
    );
  const items = state.catalog.items.filter((s) => s.manageable);
  if (!items.length) {
    content.append(
      tip("还没有可安装的 Skill。请先选择本地目录，或去找新 Skill。"),
      btn(state.practice ? "加入技能库" : "添加本地 Skill", () =>
        importDialog(p),
      ),
    );
    return;
  }
  const pick = choice(
    content,
    "Skill 来源",
    items.map((s) => [s.id, s.name + " · " + localPath(s.source)]),
  );
  const next = box("actions");
  const update = () =>
    next.replaceChildren(
      singleButton(
        items.find((s) => s.id === pick.value),
        p,
        scope,
        false,
      ),
    );
  pick.onchange = update;
  update();
  content.append(next);
}
function folderPicker(done) {
  return submit(
    "选择文件夹",
    () => api("pick-project", {}),
    ({ project }) => {
      if (project) done(project);
    },
    "pickProject",
  );
}

function singleDialog(
  s,
  project = null,
  scope = "project",
  selected = [],
  back = null,
) {
  show((state.windows ? "目录联接安装 · " : "软链接安装 · ") + s.name, true);
  content.append(sourcePanel(s), linkInstallNote());
  const signal = dialogLife.signal;
  let request = 0,
    timer,
    current = null;
  let selectedAgents = new Set(selected);
  const section = (label) => node("h3", label, "stepLabel");
  const scopes = box("scopeChoices");
  function scopeOption(key, title, note) {
    const b = btn(
      "",
      () => {
        if (scope === key) return;
        scope = key;
        selectedAgents.clear();
        refresh();
      },
      "scopeChoice",
    );
    b.setAttribute("aria-label", title);
    b.append(node("strong", title), node("small", note));
    scopes.append(b);
    return b;
  }
  if (!state.practice && s.entries.length) {
    const existing = node("details", null, "installedSummary");
    existing.append(node("summary", "已有安装位置"));
    for (const [path, agents] of installationGroups(s)) {
      existing.append(
        node(
          "strong",
          (path ? "项目安装 · " + shortName(path) : "全局安装") +
            "　" +
            [...agents]
              .map(
                ([key, entries]) =>
                  agent(key) +
                  "（" +
                  [...new Set(entries.map(kindName))].join("、") +
                  "）",
              )
              .join("、"),
        ),
      );
      if (path) existing.append(node("code", path, "realPath"));
    }
    content.append(existing);
  }
  const local = scopeOption(
    "project",
    "项目安装",
    "装到所选项目内的 Agent 技能目录",
  );
  const all = state.practice
    ? null
    : scopeOption(
        "global",
        "全局安装",
        "装到 Agent 的全局技能目录，可跨项目使用",
      );
  if (all) content.append(section("1　安装到哪里？"), scopes);
  const area = box("projectChoose");
  const title = box(
    "lineHeading",
    section(all ? "2　选择项目文件夹" : "1　练习项目"),
  );
  const pathBox = box("pickLine");
  const target = node("input");
  target.type = "text";
  target.placeholder = state.folder_picker
    ? "也可以粘贴项目根目录的完整路径"
    : "粘贴项目根目录的完整路径";
  target.autocomplete = "off";
  target.setAttribute("aria-label", "项目文件夹");
  target.value = state.practice
    ? state.suggested
    : (scope === "project" && project) || "";
  target.readOnly = state.practice;
  const projectChoices = state.project_choices;
  let choose;
  function selectFolder(val) {
    target.value = val;
    if (choose) choose.value = projectChoices.includes(val) ? val : "";
    selectedAgents.clear();
    refresh();
  }
  if (projectChoices.length && !state.practice) {
    choose = node("select");
    choose.setAttribute("aria-label", "选择项目");
    choose.add(new Option("选择已发现或已添加的项目", ""));
    for (const path of projectChoices)
      choose.add(
        new Option(
          (projectType(path) ? "工作树 · " : "") +
            shortName(path) +
            " · " +
            localPath(path),
          path,
        ),
      );
    choose.value = projectChoices.includes(project) ? project : "";
    choose.onchange = () => selectFolder(choose.value);
  }
  target.oninput = () => {
    if (choose) choose.value = "";
    selectedAgents.clear();
    refresh(true);
  };
  pathBox.append(target);
  if (state.folder_picker) pathBox.append(folderPicker(selectFolder));
  const guide = node(
    "p",
    state.practice
      ? "只在隔离的示例项目中操作。"
      : "选择你在 Agent 中打开的项目根目录。",
    "helpLine",
  );
  area.append(title, guide);
  if (choose) area.append(choose);
  area.append(pathBox);
  const status = node("p", "", "projectHint");
  status.setAttribute("role", "status");
  area.append(status);
  const agentBox = box("agentChoose");
  const hints = node("p", "", "helpLine");
  const options = box("agentOptions");
  const stage = section("");
  agentBox.append(stage, hints, options);
  const preview = submit(
    "预览安装",
    async () => {
      if (!current) throw Error("请先选定目标。");
      const key = s.key,
        info = current,
        range = scope;
      const agents = Array.from(selectedAgents);
      const path = range === "project" ? info.base : null;
      if (!info.associated) {
        await api("project", { project: path });
        await reload();
      }
      return api("single-plan", { key, scope: range, agents, project: path });
    },
    ({ plan }) => singlePreview(s, plan, [...selectedAgents]),
  );
  function toggleSubmit() {
    preview.disabled = !current || !selectedAgents.size;
    preview.textContent =
      current &&
      !current.associated &&
      Object.values(current.targets).some((t) => t.status === "create")
        ? "保存项目并预览"
        : "预览安装";
  }
  function draw(data) {
    current = data;
    const global = scope === "global";
    options.replaceChildren();
    if (!global) {
      status.textContent = data.associated
        ? "已保存的项目 · " + data.base
        : "新项目。点“保存项目并预览”会记住目录，确认安装后才创建链接。";
      status.className = "projectHint" + (data.associated ? " known" : "");
    }
    const choices = Object.entries(data.targets);
    const available = choices
      .filter(([, v]) => v.status === "create")
      .map(([k]) => k);
    if (!global && !data.associated && !available.length) {
      status.textContent = "已按实际路径核对。此目录尚未添加到项目列表。";
    }
    selectedAgents = new Set(
      [...selectedAgents].filter((k) => available.includes(k)),
    );
    const labels = {
      create: state.windows ? "新建目录联接" : "新建软链接",
      linked: state.windows ? "已有目录链接" : "已有软链接",
      original: "直接使用真源",
      conflict: "同名冲突",
      unavailable: "无法写入",
    };
    for (const [a, v] of choices) {
      const active = v.status === "create";
      const check = node("input");
      check.type = "checkbox";
      check.setAttribute("aria-label", agent(a));
      check.value = a;
      check.disabled = !active;
      check.checked = selectedAgents.has(a);
      const control = node(
        "label",
        null,
        "agentChoice" + (active ? "" : " locked"),
      );
      const label = box(
        "inlineTools",
        node("strong", agent(a)),
        badge(
          labels[v.status],
          ["conflict", "unavailable"].includes(v.status)
            ? "warn"
            : active
              ? "dim"
              : "",
        ),
      );
      const block = box("choiceBody", label);
      if (v.path) block.append(node("code", v.path, "realPath"));
      const other = s.entries.filter(
        (e) => agentMatches(e, a) && e.path !== v.path,
      );
      let note = "";
      if (!active)
        note = {
          linked: "此路径已指向这份真源，无需重复创建。",
          original: "原文件就放在这里，无需创建链接。",
          conflict: "已有其他内容，不会覆盖。",
          unavailable: "请检查目录和访问权限。",
        }[v.status];
      else if (other.some((e) => e.scope === "global"))
        note = global
          ? "已全局安装，请确认还需要这个位置。"
          : "已全局安装，通常无需再为此项目安装。";
      else if (global && other.length)
        note = "已在上方项目中安装。全局安装会扩大使用范围。";
      if (
        active &&
        other.some(
          (e) =>
            e.scope === scope &&
            e.agent !== a &&
            (global || e.project === data.base),
        )
      )
        note = "共享目录已有同一来源，请核对是否需要再建专用路径。";
      if (v.path?.replaceAll("\\", "/").includes("/.agents/skills/") && !state.practice)
        note += global
          ? "此目录可由多个 Agent 读取。"
          : "Codex 和 Antigravity 共用此路径，只建一条链接。";
      if (note) block.append(node("small", note, "choiceNote"));
      control.append(check, block);
      check.onchange = () => {
        if (check.checked) selectedAgents.add(a);
        else selectedAgents.delete(a);
        toggleSubmit();
      };
      options.append(control);
    }
    hints.textContent = available.length
      ? (state.windows ? "仅在勾选的目录创建联接。请使用可写的本地 NTFS 目录，无需管理员权限。真源变更即时可见。" : "确认后，只在勾选的目录创建软链接，原文件不动。")
      : choices.length &&
          choices.every(([, t]) => ["linked", "original"].includes(t.status))
        ? "这里已经有这份 Skill，无需重复安装。"
        : "目前没有可新增的路径，请核对下方状态或换一个文件夹。";
    toggleSubmit();
  }
  async function refresh(delay = false) {
    const token = ++request;
    clearTimeout(timer);
    current = null;
    const global = scope === "global";
    local.setAttribute("aria-pressed", String(!global));
    if (all) all.setAttribute("aria-pressed", String(global));
    area.hidden = global;
    stage.textContent =
      (global || state.practice ? "2" : "3") + "　选择 Agent 并核对安装路径";
    options.replaceChildren();
    status.className = "projectHint";
    status.textContent = "";
    const path = target.value.trim();
    agentBox.hidden = !global && !path;
    toggleSubmit();
    if (agentBox.hidden) {
      status.textContent = projectChoices.length
        ? ""
        : "选择要安装到的项目文件夹，再核对各 Agent 的路径。";
      return;
    }
    hints.textContent = "正在核对目标路径…";
    const load = async () => {
      try {
        const data = await api("target-status", {
          scope,
          project: global ? null : path,
          key: s.key,
        });
        if (signal.aborted || request !== token || !modal.open) return;
        if (data.source !== s.source)
          throw Error("原文件目录已变化，请刷新技能库。");
        draw(data);
      } catch (e) {
        if (signal.aborted || request !== token) return;
        if (global) hints.textContent = e.message;
        else {
          agentBox.hidden = true;
          status.className = "projectHint warntext";
          status.textContent = e.message;
        }
      }
    };
    if (delay) timer = setTimeout(load, 280);
    else await load();
  }
  signal.addEventListener("abort", () => clearTimeout(timer), { once: true });
  const bottom = box(
    "decisionBar",
    back ? btn("返回路径", back) : btn("查看路径", () => inspectPaths(s)),
    preview,
  );
  const manual = box("manualHosts", node("small", "应用内管理"));
  for (const [key, label] of Object.entries(state.catalog.manual_agents))
    manual.append(
      btn(
        label,
        () =>
          manualHelp(key, {
            s,
            project: target.value,
            scope,
            selected: [...selectedAgents],
          }),
        "quiet mini",
        "outward",
      ),
    );
  if (!state.practice) content.append(manual);
  content.append(area, agentBox, bottom);
  refresh();
}

function singlePreview(s, plan, selected) {
  show("预览安装 · " + s.name, true);
  if (plan.actions.some((a) => a.source !== s.source)) {
    content.append(tip("真源目录已变化，请刷新后重新选择。", true));
    return;
  }
  const global = plan.scope === "global";
  const amount = (k) => plan.actions.filter((a) => a.action === k).length;
  const target = global
    ? "全局安装 · 当前用户"
    : "项目安装 · " + shortName(plan.project);
  content.append(
    sourcePanel(s),
    linkInstallNote(),
    box(
      "lineHeading linkTitle",
      node("h3", target),
      badge("新增 " + amount("create") + (state.windows ? " 条目录联接" : " 条软链接")),
    ),
  );
  if (!global) content.append(node("p", plan.project, "realPath"));
  for (const a of plan.actions) {
    const labels = {
      create: state.windows ? "新建目录联接" : "新建软链接",
      keep: a.destination === a.source ? "保留真源" : state.windows ? "保留已有目录链接" : "保留已有软链接",
      conflict: "同名冲突",
    };
    content.append(
      box(
        "reviewPath",
        node(
          "strong",
          (!global &&
          ["codex", "antigravity"].includes(a.adapter) &&
          selected.includes("antigravity") &&
          selected.includes("codex") &&
          a.destination.replaceAll("\\", "/").includes("/.agents/skills/")
            ? "Codex、Antigravity 共用"
            : agent(a.adapter)) +
            " · " +
            labels[a.action],
        ),
        node("code", a.destination, "realPath"),
      ),
    );
  }
  const back = btn("返回调整", () =>
    singleDialog(s, global ? null : plan.project, plan.scope, selected),
  );
  if (plan.conflicts.length || !amount("create")) {
    content.append(
      tip(
        plan.conflicts.length
          ? "检测到同名冲突，不会覆盖原有文件。"
          : "已有这些路径，无需重复创建。",
        !!plan.conflicts.length,
      ),
      actions(back),
    );
    return;
  }
  const confirm = submit(
    global ? "确认全局安装" : "确认安装",
    () =>
      api("single-apply", {
        plan_id: plan.id,
        confirmed: true,
        confirm_global: global && agree.checked,
      }),
    ({ record }) => {
      resetLibraryFilters();
      if (!global) preferredProject = record.project;
      finish(
        global ? "installs" : "projects",
        "安装后已复核 " + record.created.length + (state.windows ? " 条新目录联接。" : " 条新软链接。"),
        () => recordDialog(record),
      );
    },
  );
  const agree = node("input");
  agree.type = "checkbox";
  if (global) {
    const label = node("label", null, "option warning");
    label.append(
      agree,
      node("span", "我确认将此 Skill 安装到当前用户的全局目录"),
    );
    confirm.disabled = true;
    agree.onchange = () => (confirm.disabled = !agree.checked);
    content.append(label);
  }
  content.append(box("decisionBar", back, confirm));
}
function skillsHeading(groups, waiting, description, ...tools) {
  heading("我的技能", description, ...tools);
  const tabs = box("skillSwitch");
  tabs.setAttribute("role", "group");
  tabs.setAttribute("aria-label", "技能状态");
  function tab(label, count, selected, destination) {
    const control = btn(label, () => {
      resetLibraryFilters();
      go(destination);
    });
    control.setAttribute("aria-pressed", String(selected));
    control.append(node("span", count, "statusCount"));
    tabs.append(control);
    return control;
  }
  tab("已安装", groups.installed.length, !waiting, "installed");
  tab(
    state.practice ? "未安装" : "已下载未安装",
    groups.waiting.length,
    waiting,
    "downloads",
  );
  page.append(tabs);
  if (!waiting) page.append(alertsStrip());
  return tabs;
}

function libraryView() {
  const groups = skillGroups(state.catalog.items);
  const view = skillView(location.hash, groups);
  if (view === "global" || view === "project") return installsView(groups);
  const waiting = view === "none";
  const hasUsage =
    !state.practice && Object.keys(state.activity?.sources || {}).length > 0;
  if (browse.scope !== view) resetLibraryFilters({ scope: view });
  const items = waiting
    ? groups.waiting
    : groups.installed.sort(
        (a, b) => Number(where(b) === "both") - Number(where(a) === "both"),
      );
  const selection = skillsHeading(
    groups,
    waiting,
    state.practice
      ? "独立练习 · 在这里阅读示例或安装到练习项目。"
      : waiting
        ? "点“查看与学习”阅读原件。需要使用时，点“安装管理 → 安装到 Agent 目录”，预览并确认后才创建链接。"
        : hasUsage
          ? "同一份原件在多个位置安装只显示一行。点击使用次数可查看各 Agent 的使用情况。"
          : "每行对应一份原件。在「全库使用统计」选择记录来源后，可以查看使用次数和最近使用时间。",
    !state.practice &&
      waiting &&
      btn("找 Skill", () => openMarket(), "primary", "find"),
    btn(
      state.practice ? "加入技能库" : "添加本地 Skill",
      () => importDialog(),
      state.practice ? "primary" : "",
      "plus",
    ),
  );
  const table = box(waiting ? "locTable waitingTable" : "locTable");
  const toolbar = box(waiting ? "filters waitingFilters" : "filters");
  const count = box("locFoot");
  const filters = {};
  function picker(label, values, key) {
    const select = node("select");
    filters[key] = select;
    select.setAttribute("aria-label", label);
    for (const [value, name] of values) select.add(new Option(name, value));
    select.value = browse[key];
    if (select.selectedIndex < 0) select.value = browse[key] = "";
    select.onchange = () => {
      if (key === "agent" && state.catalog.manual_agents[select.value]) {
        const manual = select.value;
        select.value = browse.agent;
        return manualHelp(manual);
      }
      changeLibraryFilter(browse, key, select.value);
      filter();
    };
    return select;
  }
  const inputs = node("input");
  inputs.type = "search";
  inputs.placeholder = waiting
    ? "搜索技能、标签、备注或原文件目录"
    : "搜索 Skill、标签、备注、项目或路径";
  inputs.setAttribute("aria-label", "搜索技能库");
  inputs.value = browse.q;
  inputs.oninput = () => {
    changeLibraryFilter(browse, "q", inputs.value);
    filter();
  };
  const projectList = waiting ? [] : installedProjects();
  const advanced = box("libraryPanel");
  advanced.id = "library-filters";
  advanced.hidden = true;
  const more = btn(
    "更多筛选",
    () => {
      advanced.hidden = !advanced.hidden;
      more.setAttribute("aria-expanded", String(!advanced.hidden));
      updateChips();
    },
    "moreFilters",
    "install",
  );
  more.setAttribute("aria-controls", advanced.id);
  more.setAttribute("aria-expanded", "false");
  const number = node("span", null, "filterNumber");
  more.append(number);
  const reset = btn(
    "重置",
    () => {
      resetLibraryFilters({ scope: view });
      inputs.value = "";
      filter();
      inputs.focus();
    },
    "quiet resetFilters",
  );
  toolbar.append(inputs);
  if (!waiting)
    toolbar.append(
      picker("Agent", agentFilters(), "agent"),
      picker(
        "筛选项目",
        [
          ["", "不限项目"],
          ...(projectList.length
            ? [["*", "所有已安装项目（" + projectList.length + "）"]]
            : []),
          ...projectList.map(([path, group]) => [
            path,
            (projectType(path) ? "工作树 · " : "") +
              shortName(path) +
              "（" +
              group.items.length +
              "） · " +
              localPath(path),
          ]),
        ],
        "project",
      ),
    );
  toolbar.append(more, reset);

  const fields = box("libraryFields");
  const labels = new Map();
  function field(container, key, label, options) {
    labels.set(key, label);
    const wrap = node("label", null, "libraryField");
    wrap.append(
      node("span", label),
      picker(label, [["", "不限"], ...options], key),
    );
    container.append(wrap);
  }
  if (!state.practice) {
    if (!waiting)
      field(fields, "range", "安装范围", [
        ["global", "仅全局安装"],
        ["project", "仅项目安装"],
        ["both", "全局和项目都已安装"],
      ]);
    field(fields, "origin", "文件来源", [
      ["github", "GitHub（含 skills.sh）"],
      ["tencent", "腾讯 SkillHub"],
      ["local", "本地添加"],
      ["unregistered", "本机发现"],
      ["plugin", "插件缓存"],
    ]);
  }
  if (!waiting)
    field(fields, "kind", "安装形式", [
      ["symlink", "软链接"],
      ["directory", "实体目录"],
    ]);
  field(fields, "version", "版本号", [
    ["declared", "已声明版本"],
    ["missing", "未声明版本"],
  ]);
  const toggles = box("libraryToggles");
  function toggle(key, text, tag, help) {
    const control = node("input");
    control.type = "checkbox";
    control.onchange = () => {
      changeLibraryFilter(browse, key, control.checked);
      filter();
    };
    filters[key] = control;
    labels.set(key, tag);
    const label = node("label", null, "libraryChange");
    label.append(control, node("span", text));
    label.title = help;
    toggles.append(label);
  }
  if (!state.practice) {
    const mine = box("libraryFields personalFilters");
    const opts = (arr) => arr.map((v) => [v, v]);
    field(mine, "tag", "按标签筛选", opts(noteTags()));
    field(mine, "feeling", "按使用感受筛选", opts(feelings));
    field(mine, "stage", "按学习状态筛选", opts(studyStages));
    field(mine, "stars", "我的评分", [
      ...[5, 4, 3, 2, 1].map((v) => [String(v), v + " 星"]),
      ["0", "未评分"],
    ]);
    if (hasUsage) field(mine, "frequency", "使用情况", usageOptions);
    else browse.frequency = "";
    advanced.append(mine);
    toggle("favorite", "只看收藏", "我的收藏", "只看自己标星的 Skill");
  }
  if (!state.practice)
    toggle(
      "downloaded",
      "只看 Skill Hub 下载的",
      "由 Skill Hub 下载",
      "有下载记录且仍能在本机打开的 Skill，包含已安装和未安装的文件。",
    );
  toggle(
    "changed",
    "只看内容或版本有变化的",
    "内容或版本有变化",
    "与本机保存的版本记录比较。点版本号可查看或记录版本，未记录的 Skill 不计入。",
  );

  const diagnostics = node("details", null, "libraryDiagnostics");
  const diagnosticsLabel = node("summary", "排查条件");
  const checks = box("libraryFields");
  field(checks, "registry", "技能库登记", [
    ["known", "已登记"],
    ["found", "未登记"],
  ]);
  if (!waiting)
    field(checks, "method", "安装记录", [
      ["hub", "Skill Hub 安装"],
      ["skills-lock", "有 skills 锁文件线索"],
      ["plugin", "插件缓存"],
      ["unknown", "未确认安装方式"],
    ]);
  diagnostics.append(diagnosticsLabel, checks);
  advanced.append(fields, toggles, diagnostics);
  advanced.onkeydown = (event) => {
    if (event.key === "Escape") {
      more.click();
      more.focus();
    }
  };
  const chips = box("libraryChips");
  function updateChips() {
    const selected = [...labels.keys()].filter((key) => browse[key]);
    number.hidden = !selected.length;
    number.textContent = selected.length;
    diagnosticsLabel.textContent =
      "排查条件" +
      ([browse.registry, browse.method].some(Boolean) ? " · 已启用" : "");
    chips.hidden = !selected.length || !advanced.hidden;
    chips.replaceChildren();
    if (chips.hidden) return;
    for (const key of selected) {
      const label =
        labels.get(key) +
        (filters[key].type === "checkbox"
          ? ""
          : " · " + filters[key].selectedOptions[0].textContent);
      const chip = btn(
        label,
        () => {
          changeLibraryFilter(
            browse,
            key,
            filters[key].type === "checkbox" ? false : "",
          );
          filter();
          (chips.querySelector("button") || more).focus();
        },
        "filterChip",
      );
      chip.setAttribute("aria-label", "清除筛选 " + label);
      chip.append(icon("close"));
      chips.append(chip);
    }
  }
  const summary = box("coverageLine", node("span", null, "coverageSummary"));
  summary.firstElementChild.setAttribute("aria-live", "polite");
  if (!waiting) {
    const links = actions();
    if (!state.practice)
      links.append(
        btn("全局安装", () => go("installs"), "quiet mini", "install"),
      );
    links.append(btn("项目安装", () => go("projects"), "quiet mini", "branch"));
    summary.append(links);
  }
  if (!state.practice) {
    const controls = box("personalControls");
    const saved = btn(
      "☆ 我的收藏",
      () => {
        changeLibraryFilter(browse, "favorite", !browse.favorite);
        filter();
      },
      "mini favoriteFilter",
    );
    const order = node("label", null, "libraryOrder");
    const choices = [["", "默认顺序"]];
    if (hasUsage)
      choices.push(
        ["uses-desc", "近 30 天使用次数从多到少"],
        ["uses-asc", "近 30 天使用次数从少到多"],
        ["recent", "最近使用优先"],
        ["days", "近 30 天使用天数多的优先"],
      );
    choices.push(["stars", "评分高的优先"]);
    order.append(node("span", "排序"), picker("排序方式", choices, "order"));
    controls.append(
      saved,
      btn("全库使用统计", usageOverview, "mini", "clock"),
      order,
    );
    page.append(controls);
  }
  page.append(toolbar, advanced, chips, summary, table, count);
  function resetPage(n) {
    browse.page = n;
    filter();
    selection.scrollIntoView({ block: "nearest" });
  }
  function paths(s, scope) {
    const global = scope === "global";
    const target = box("destinations " + scope);
    target.append(
      node("small", global ? "全局安装" : "项目安装", "mobileLabel"),
    );
    const groups = [
      ...installationGroups(
        {
          ...s,
          entries: s.entries.filter((e) =>
            entryMatches(e, {
              agent: browse.agent,
              kind: browse.kind,
              method: browse.method,
            }),
          ),
        },
        browse.project === "*" ? "" : browse.project,
      ),
    ].filter(([project]) => (global ? !project : !!project));
    if (!groups.length) {
      target.append(
        node(
          "span",
          s.entries.some((e) => e.scope === scope)
            ? "已安装，当前筛选未匹配"
            : "未检测到",
          "absent",
        ),
      );
      return target;
    }
    const more = node("details", null, "moreProjects");
    const names = groups.map(([path]) => path && shortName(path));
    if (groups.length > 1)
      more.append(node("summary", "另有 " + (groups.length - 1) + " 个项目"));
    for (const [i, [project, agents]] of groups.entries()) {
      const block = box("installBlock");
      if (project) {
        block.append(projectLink(project));
        if (
          browse.project === project ||
          names.indexOf(names[i]) !== names.lastIndexOf(names[i])
        )
          block.append(node("p", project, "sourcePath"));
      }
      for (const [key, entries] of agents) {
        const line = box(
          "endpoint",
          box("agentSummary", node("b", agent(key))),
        );
        linkSummary(s, entries, line.firstElementChild);
        if (
          browse.agent &&
          browse.agent !== key &&
          entries.some((e) => agentMatches(e, browse.agent))
        )
          line.append(
            node(
              "small",
              "共享 · " + agent(browse.agent) + " 可能读取",
              "sharedPath",
            ),
          );
        for (const e of entries) {
          const short =
            !global && e.path.startsWith(project + "/")
              ? "." + e.path.slice(project.length)
              : localPath(e.path);
          if (e.kind === "symlink") {
            const split = short.lastIndexOf("/") + 1;
            const note = node("code", short.slice(0, split), "linkPath");
            note.append(node("wbr"), short.slice(split));
            note.title = e.path + " → " + s.source + " · " + methodName(e);
            line.append(note);
          }
          if (e.evidence)
            line.append(node("small", observedLabel(e), "hostState"));
        }
        block.append(line);
      }
      (i === 0 ? target : more).append(block);
    }
    if (groups.length > 1) target.append(more);
    return target;
  }
  function filter() {
    for (const [key, control] of Object.entries(filters)) {
      if (control.type === "checkbox") control.checked = browse[key];
      else if (control.value !== browse[key]) control.value = browse[key];
    }
    updateChips();
    reset.disabled = !browse.q && !Object.keys(filters).some((k) => browse[k]);
    const matches = items.filter((s) => libraryMatches(s, browse));
    if (!state.practice) {
      const saved = page.querySelector(".favoriteFilter");
      saved.textContent =
        (browse.favorite ? "★ " : "☆ ") +
        "我的收藏 " +
        items.filter((i) => i.personal?.favorite).length;
      saved.setAttribute("aria-pressed", String(!!browse.favorite));
      if (browse.order) sortPersonal(matches, browse.order);
    }
    if (waiting) {
      summary.hidden = reset.disabled;
      summary.firstElementChild.textContent = matches.length + " 个匹配的技能";
    } else if (browse.project) {
      summary.firstElementChild.textContent =
        "项目安装 · " +
        (browse.project === "*" ? "全部已安装项目" : browse.project) +
        "　" +
        matches.length +
        " 个匹配的 Skill";
    } else {
      summary.firstElementChild.textContent =
        matches.length + " 个 Skill　安装状态以已检查的目录为准";
    }
    const pageSize = 24,
      pages = Math.max(1, Math.ceil(matches.length / pageSize));
    browse.page = Math.min(pages - 1, browse.page);
    table.replaceChildren(
      box(
        "locRow columnNames",
        ...[
          "Skill / 真源目录",
          "版本 / 变化",
          ...(waiting ? [] : ["全局安装", "项目安装"]),
          "操作",
        ].map((t) => node("span", t)),
      ),
    );
    for (const s of matches.slice(
      browse.page * pageSize,
      (browse.page + 1) * pageSize,
    )) {
      const filters = { project: browse.project, agent: browse.agent };
      const peerCount = sameNameSources(s).length;
      const src = node("p", localPath(s.source), "sourcePath");
      src.title = s.source;
      const title = btn(s.name, () => inspectPaths(s, false, filters), "skillTitle");
      const source = box(
        "skillIdentity",
        state.practice ? title : box("personalTitle", quickStar(s), title),
        hasUsage && usageShortcut(s),
        sourceIdentity(s),
        src,
        box(
          "itemTags",
          badge(
            s.available
              ? (isDownload(s) ? "已下载 · " : "") + originName(s)
              : "来源失效",
            !s.available ? "warn" : s.key ? "" : "dim",
          ),
          where(s) === "none" && badge("未检测到安装", "dim"),
          where(s) === "both" && badge("全局和项目都已安装"),
          peerCount > 0 &&
            btn(
              "另有 " + peerCount + " 个同名目录",
              () => inspectPaths(s, true, filters),
              "peerButton",
            ),
          s.repository && node("small", s.repository),
        ),
      );
      if (!state.practice) source.append(personalFacts(s));
      const v = s.version;
      const version = versionShortcut(s, filters.project, filters.agent);
      const meta = box(
        "skillMeta",
        node("small", "版本 / 变化", "mobileLabel"),
        version,
        !["content", "version"].includes(v.change) &&
          node("small", changeName(v)),
        ["content", "version"].includes(v.change) &&
          badge(changeName(v), "warn"),
      );
      const controls = skillActions(s, filters);
      table.append(
        box(
          "locRow",
          source,
          meta,
          !waiting && paths(s, "global"),
          !waiting && paths(s, "project"),
          controls,
        ),
      );
    }
    if (!items.length) {
      if (waiting)
        empty(
          table,
          state.practice ? "还没有练习技能" : "没有待安装的技能",
          state.practice
            ? "点“加入技能库”选择本地练习示例。"
            : "在“找 Skill”下载，或添加本机已有的原件。",
        );
      else
        empty(
          table,
          "未检测到已安装的技能",
          "可以先选择一份本地技能安装，或在项目安装中添加检查目录。",
          btn(state.practice ? "查看未安装" : "查看待安装的技能", () =>
            go("downloads"),
          ),
        );
    } else if (!matches.length)
      empty(table, "未找到匹配的 Skill", "请更换关键词或重置筛选。");
    const prev = btn("上一页", () => resetPage(browse.page - 1), "mini"),
      next = btn("下一页", () => resetPage(browse.page + 1), "mini");
    prev.disabled = !browse.page;
    next.disabled = browse.page + 1 >= pages;
    count.replaceChildren(
      node(
        "span",
        "共 " +
          matches.length +
          " 个 Skill · 第 " +
          (browse.page + 1) +
          " / " +
          pages +
          " 页",
      ),
      actions(prev, next),
    );
  }
  filter();
}

function bundleRow(p) {
  const actionsForKit = actions();
  if (p.managed && !p.linked)
    actionsForKit.append(
      btn(
        "选择 Skill",
        () => pickMembers(p),
        p.skills.length ? "mini" : "primary mini",
        "plus",
      ),
    );
  if (p.skills.length || p.linked)
    actionsForKit.append(
      btn(p.managed ? "复制调整" : "复制为我的套装", () => bundle(p), "mini"),
    );
  if (p.skills.length)
    actionsForKit.append(
      btn(
        "分发到项目",
        () => distribute(null, p.name),
        p.managed ? "primary mini" : "mini",
        "branch",
      ),
    );
  const details = box(
    "info",
    box(
      "bundleName",
      node("h3", p.name),
      badge(p.skills.length + " 个 Skill", p.skills.length ? "" : "dim"),
      p.linked && badge("已关联 " + p.linked + " 个项目", "dim"),
    ),
  );
  if (p.description) details.append(node("p", p.description));
  details.append(node("p", "目标 Agent · " + bundleAgents(p)));
  if (!p.skills.length)
    details.append(
      node("p", "选择 Skill 后，即可预览项目分发。", "marketNote"),
    );
  if (p.managed && p.linked)
    details.append(
      node("p", "此套装已关联项目。需要增减成员时，请复制调整。", "marketNote"),
    );
  if (p.skills.length) {
    const members = node("details", null, "kitMembers");
    members.append(node("summary", "查看成员"));
    const entries = box("kitPills");
    for (const key of p.skills) {
      const s = state.catalog.items.find((item) => item.keys.includes(key));
      const item = s
        ? btn(s.name, () => inspectPaths(s), "mini")
        : badge(key + " · 未找到", "warn");
      if (s) item.title = s.source;
      entries.append(item);
    }
    members.append(entries);
    details.append(members);
  }
  return box("row bundleRow", details, actionsForKit);
}
function bundlesView() {
  const mine = myBundles(),
    existing = state.profiles.filter((p) => !p.managed);
  const create = btn("创建套装", () => bundle(), "primary", "plus");
  heading(
    "套装管理",
    "把常一起用的 Skill 存成一份清单，方便在多个项目中重复安装。",
    mine.length && create,
  );
  const steps = box("bundleGuide");
  for (const [i, title, desc] of [
    ["1", "创建套装", "起个名字，选好分发时使用的 Agent。"],
    ["2", "选择 Skill", "在这里勾选，或在“我的技能”点“安装管理 → 加入套装”。"],
    ["3", "分发到项目", "选好项目，预览并确认后才会安装。"],
  ])
    steps.append(box("bundleStep", node("span", i), info(title, desc)));
  page.append(steps);
  const list = panel();
  list.classList.add("myBundles");
  if (!mine.length) {
    list.append(
      box(
        "newBundle",
        box("kitIcon", icon("box")),
        node("h3", "还没有创建套装"),
        node(
          "p",
          "例如，把资料整理和文案检查放进“写作工具”。加入套装不会安装，也不会改变调用顺序。",
        ),
        create,
      ),
    );
  } else {
    list.append(
      box(
        "bundleName kitHeader",
        node("h3", "我的套装"),
        badge(mine.length),
        node("small", "加入套装不会安装，也不会改变 Skill 的调用顺序。"),
      ),
    );
    for (const p of mine) list.append(bundleRow(p));
  }
  if (existing.length) {
    const older = node("details", null, "legacyBundles panel");
    const summary = node("summary");
    summary.append(
      node("strong", "已有本地配置"),
      badge(existing.length, "dim"),
      node("span", "从本机 profiles 目录读取，未计入我的套装"),
    );
    older.append(
      summary,
      node(
        "p",
        "这些清单来自本机已有的配置文件，可能由旧版或其他工具创建。原有项目关联已保留。需要调整时，可以复制为自己的套装。",
      ),
      node("code", state.root + "/profiles", "realPath"),
    );
    for (const p of existing) older.append(bundleRow(p));
    page.append(older);
  }
}

let preferredProject = "";
function showProjectInstalls(path) {
  resetLibraryFilters({ scope: "installed", project: path || "" });
  go("installed");
}
function projectLink(path, label = shortName(path)) {
  const link = btn(
    label,
    () => {
      preferredProject = path;
      go("projects");
    },
    "projectNameLink",
    "branch",
  );
  link.title = "查看项目安装 · " + path;
  return link;
}
function installedSkillRow(s, path, activeAgent = "") {
  const groups = installationGroups(s);
  const locations = groups.get(path);
  const projects = path ? [] : [...groups.keys()].filter(Boolean);
  const labels = projectLabels(projects);
  const agents = box("projectAgentList");
  for (const [key, allEntries] of locations) {
    const entries = allEntries.filter((e) => agentMatches(e, activeAgent));
    if (!entries.length) continue;
    const kinds = [...new Set(entries.map(kindName))].join("、");
    const multiplicity =
      entries.length > 1 ? " · " + entries.length + " 个位置" : "";
    const tag = node(
      "span",
      (activeAgent && key !== activeAgent
        ? agent(activeAgent) + " · 共享路径"
        : agent(key)) +
        " · " +
        kinds +
        multiplicity,
      "projectAgent",
    );
    tag.title =
      entries.map((e) => e.path).join("\n") + " " + sharedLabel(entries);
    agents.append(tag);
  }
  const openPaths = () =>
    inspectPaths(s, false, { project: path, agent: activeAgent });
  const name = btn(s.name, openPaths, "skillTitle");
  const version = versionShortcut(s, path, activeAgent);
  return box(
    "installedSkillRow",
    box(
      "info",
      box(
        "projectSkillName",
        name,
        version,
        where(s) === "both" &&
          badge(path ? "也已全局安装" : "也有项目安装", "dim"),
      ),
      agents,
      projects.length &&
        box(
          "projectAgentList",
          ...projects.map((p, i) => projectLink(p, localPath(labels[i]))),
        ),
      node(
        "p",
        (s.source_state === "directory" ? "真源　" : "目录　") +
          localPath(s.source),
        "sourcePath",
      ),
    ),
    skillActions(s, { project: path, agent: activeAgent }),
  );
}
function installsView(groups) {
  const summary = installationSummary(state);
  const project = state.practice || location.hash === "#projects";
  const { total, both, globalItems, projectCount } = summary;
  const canInstall = state.catalog.items.some((s) => s.manageable);
  skillsHeading(
    groups,
    false,
    state.practice
      ? "独立练习只查看练习项目中的安装。"
      : "共检测到 " +
          total +
          " 个已安装的 Skill。" +
          (both
            ? "其中 " + both + " 个同时装在全局和项目，总数只计一次。"
            : "点“已安装”返回技能列表。"),
    project
      ? btn("添加项目目录", () => associate(), "primary", "plus")
      : canInstall
        ? btn("安装到全局", () => selectOne(null, "global"), "primary", "plus")
        : btn("找 Skill", () => openMarket(), "primary", "find"),
  );
  if (!state.practice) {
    const ranges = box("scopeTabs installScopes");
    ranges.setAttribute("role", "group");
    ranges.setAttribute("aria-label", "安装范围");
    for (const [id, label, amount, selected] of [
      ["installed", "全部已安装", total, false],
      ["installs", "全局安装", globalItems.length, !project],
      ["projects", "项目安装", projectCount, project],
    ]) {
      const b = btn(label, () => {
        if (!selected) go(id);
      });
      b.setAttribute("aria-pressed", String(selected));
      b.append(node("span", amount + " 个 Skill"));
      ranges.append(b);
    }
    page.append(ranges);
  }
  if (project) projectsView(summary);
  else globalView(globalItems);
}

function globalView(items) {
  page.append(
    node(
      "p",
      "全局安装供当前用户跨项目使用。点“安装管理 → 查看路径”核对各 Agent 的安装位置。实际调用请在 Agent 中验证。",
      "projectHintLine",
    ),
  );
  if (!items.length) {
    empty(
      panel(),
      "未检测到全局安装",
      "进入已下载未安装列表，选择技能，点“安装管理 → 安装到 Agent 目录”，选择全局安装。",
      btn("查看待安装的技能", () => go("downloads")),
    );
    return;
  }
  const query = node("input");
  query.type = "search";
  query.placeholder = "搜索 Skill、Agent 或路径";
  query.setAttribute("aria-label", "搜索全局安装");
  const filter = node("select");
  filter.setAttribute("aria-label", "全局 Agent");
  for (const [key, label] of agentFilters()) filter.add(new Option(label, key));
  const toolbar = box("globalFilters", query, filter);
  const list = box("projectCard globalList");
  const foot = box("locFoot");
  page.append(toolbar, list, foot);
  function draw(index = 0) {
    const matches = globalMatches(items, query.value, filter.value);
    const size = 16;
    const pages = Math.max(1, Math.ceil(matches.length / size));
    list.replaceChildren();
    for (const item of matches.slice(index * size, (index + 1) * size))
      list.append(installedSkillRow(item, "", filter.value));
    if (!matches.length)
      empty(list, "未找到匹配的全局安装", "请更换关键词或 Agent。");
    const change = (n) => {
      draw(n);
      toolbar.scrollIntoView({ block: "nearest" });
    };
    const prev = btn("上一页", () => change(index - 1), "mini");
    const next = btn("下一页", () => change(index + 1), "mini");
    prev.disabled = !index;
    next.disabled = index + 1 >= pages;
    foot.replaceChildren(
      node(
        "span",
        "共 " +
          matches.length +
          " 个 Skill · 第 " +
          (index + 1) +
          " / " +
          pages +
          " 页",
      ),
      actions(prev, next),
    );
  }
  query.oninput = () => draw();
  let previous = "";
  filter.onchange = () => {
    if (state.catalog.manual_agents[filter.value]) {
      manualHelp(filter.value);
      filter.value = previous;
      return;
    }
    previous = filter.value;
    draw();
  };
  draw();
}

function projectsView({ installedFolders, otherFolders }) {
  if (!state.practice) {
    page.append(
      box(
        "projectCounts",
        box(
          "info",
          node(
            "strong",
            installedFolders.length
              ? "已安装 Skill 的项目 · " + installedFolders.length + " 个"
              : "未检测到装有 Skill 的项目",
          ),
          node(
            "p",
            (installedFolders.some((f) => projectType(f.path))
              ? "其中 " +
                installedFolders.filter((f) => projectType(f.path)).length +
                " 个是 Codex 工作树，按路径单列。"
              : "") + "按实际安装位置统计。自动发现不会登记或修改项目。",
          ),
        ),
      ),
    );
  }
  const cards = [];
  const query = node("input", null, "projectSearch");
  const resultNote = node("small", null, "projectMatchCount");
  const emptyHeading = node(
    "h3",
    "未检测到安装的目录 · " + otherFolders.length + " 个",
    "otherFolders",
  );
  if (!state.practice) {
    query.type = "search";
    query.placeholder = "查找项目名、路径或 Skill";
    query.setAttribute("aria-label", "搜索已安装项目");
    resultNote.setAttribute("aria-live", "polite");
    page.append(projectScopeNote(), box("projectSearchBar", query, resultNote));
  }
  function appendFolders(folders) {
    const ordered = [...folders].sort(
      (a, b) =>
        Number(b.path === preferredProject) -
          Number(a.path === preferredProject) ||
        Number(!!projectType(a.path)) - Number(!!projectType(b.path)) ||
        shortName(a.path).localeCompare(shortName(b.path), "zh-CN"),
    );
    for (const { path, managed: p, installed } of ordered) {
      const card = box(
        "projectCard" +
          (path === preferredProject &&
          installedFolders.length + otherFolders.length > 1
            ? " chosenProject"
            : ""),
      );
      const isHub = path === state.root;
      const canAdd =
        !p &&
        (state.project_choices.includes(path) ||
          (path === state.suggested && state.can_add_startup));
      const label = p
        ? "已添加"
        : isHub
          ? "工作台目录 · 仅查看"
          : canAdd
            ? path === state.suggested
              ? "启动目录"
              : "自动发现"
            : "仅查看";
      const heading = box(
        "projectTitle",
        node("h3", p?.name || shortName(path)),
        badge(label, p ? "" : "dim"),
        projectType(path) && badge("Codex 工作树", "dim"),
      );
      const target = node("code", path, "realPath");
      const top = box(
        "projectCardHead",
        box("info", heading, box("linkLine", target, copyPath(path, target))),
      );
      if (p || canAdd)
        top.append(
          btn("安装单个 Skill", () => selectOne(path), "primary mini", "plus"),
        );
      card.append(top);
      if (!p && !canAdd)
        card.append(
          node(
            "p",
            isHub
              ? "这是 Skill Hub 自己的工作目录。可查看已有安装，不能在这里新增安装。"
              : "可以查看已有安装。要新增安装，请选择独立的工作目录。",
            "projectExplanation",
          ),
        );
      const issues = p
        ? [
            [p.drift.missing, "缺失"],
            [p.drift.extra, "多余"],
            [p.health.broken, "断链"],
            [p.health.foreign, "未登记"],
          ]
            .filter(([n]) => n)
            .map(([n, name]) => name + " " + n)
        : [];
      if (p && (p.health.broken === null || p.drift.missing === null))
        issues.push("部分目录未能检查");
      const status = box(
        "projectMeta",
        node(
          "strong",
          installed.items.length +
            " 个 Skill · " +
            installed.paths +
            " 个项目安装位置",
        ),
        issues.length && badge(issues.join(" · "), "warn"),
        installed.items.length &&
          healthButton(
            { project: path, items: installed.items },
            "体检项目中的 Skill",
            "quiet mini",
          ),
      );
      if (installed.items.length || issues.length) card.append(status);
      const limit =
        installedFolders.length > 5 && path !== preferredProject ? 2 : 5;
      if (installed.items.length) {
        for (const s of installed.items.slice(0, limit))
          card.append(installedSkillRow(s, path));
      } else {
        const unavailable = state.catalog.coverage.some(
          (x) => x.project === path && x.status === "unavailable",
        );
        card.append(
          node(
            "p",
            unavailable
              ? "部分目录无法读取，请在技能库的“安装检查”中核对。"
              : p
                ? "还没有在这个项目中检测到 Skill。点“安装单个 Skill”选择要安装的内容。"
                : "没有检测到项目安装。",
            "projectExplanation",
          ),
        );
      }
      const controls = box("projectFooter");
      if (installed.items.length > limit) {
        const extra = box("extraInstalls");
        extra.hidden = true;
        card.append(extra);
        const expandLabel =
          "展开其余 " + (installed.items.length - limit) + " 个 Skill";
        const expand = btn(
          expandLabel,
          () => {
            if (!extra.childElementCount)
              for (const s of installed.items.slice(limit))
                extra.append(installedSkillRow(s, path));
            extra.hidden = !extra.hidden;
            expand.textContent = extra.hidden ? expandLabel : "收起";
            expand.setAttribute("aria-expanded", String(!extra.hidden));
          },
          "quiet",
        );
        expand.setAttribute("aria-expanded", "false");
        controls.append(expand);
      }
      if (installed.items.length)
        controls.append(
          btn("按此项目筛选", () => showProjectInstalls(path), "quiet"),
        );
      controls.append(
        ...[
          p && btn("查看详情", () => projectDetails(p), "quiet"),
          canAdd && btn("保存项目目录", () => associate(null, path), "quiet"),
        ].filter(Boolean),
      );
      if (controls.childElementCount) card.append(controls);
      cards.push({
        card,
        installed: !!installed.items.length,
        text: [path, p?.name, ...installed.items.map((s) => s.name)]
          .join(" ")
          .toLowerCase(),
      });
      page.append(card);
    }
  }
  appendFolders(installedFolders);
  if (otherFolders.length) {
    page.append(emptyHeading);
    appendFolders(otherFolders);
  }
  query.oninput = () => {
    const key = query.value.trim().toLowerCase();
    let visible = 0,
      empty = 0;
    for (const item of cards) {
      item.card.hidden = !item.text.includes(key);
      if (!item.card.hidden) {
        visible++;
        if (!item.installed) empty++;
      }
    }
    emptyHeading.hidden = !empty;
    emptyHeading.textContent = "未检测到安装的目录 · " + empty + " 个";
    resultNote.textContent = key
      ? visible
        ? "匹配 " + visible + " 个目录"
        : "没有匹配的项目"
      : "";
  };
  if (state.inactive_projects.length) {
    const old = node("details", null, "linkLedger");
    old.append(
      node("summary", state.inactive_projects.length + " 个旧项目目录不可用"),
    );
    old.append(
      node(
        "p",
        "这些目录已不存在或不能作为安装目标。旧记录已保留，未计入可选项目。",
      ),
    );
    for (const p of state.inactive_projects)
      old.append(node("p", p.path, "path"));
    page.append(old);
  }
}
function projectDetails(p) {
  show(p.name);
  content.append(
    info(
      p.installed + " 个项目安装位置",
      p.profiles.length ? "套装　" + p.profiles.join("、") : "未应用套装",
      p.path,
    ),
  );
  const installed = projectInstallations(state.catalog.items).get(p.path);
  for (const s of installed?.items || []) {
    const agents = installationGroups(s).get(p.path);
    content.append(
      box(
        "row",
        info(s.name, [...agents.keys()].map(agent).join(" · ")),
        skillActions(s, { project: p.path }),
      ),
    );
  }
  content.append(
    tip("核对项目中的安装路径，或从操作记录重新核验本次分发。"),
    actions(
      submit(
        "检查安装路径",
        () => api("project-scan", { project: p.path }),
        (data) => {
          show("项目中的路径");
          content.append(
            info(
              p.name,
              data.entries.length +
                " 个安装位置 · " +
                data.issues.length +
                " 处路径异常",
              p.path,
            ),
          );
          for (const issue of data.issues)
            content.append(
              tip(issue.kind + " · " + issue.name + "　" + issue.detail, true),
            );
          for (const e of data.entries)
            content.append(
              box(
                "row",
                info(
                  e.name,
                  agent(e.agent) + " · " + e.kind + "　" + e.path,
                  e.source,
                ),
              ),
            );
          if (data.status !== "complete")
            content.append(
              tip("部分目录不存在或未能读取，本次结果可能不完整。", true),
            );
        },
      ),
      btn("分发套装", () => distribute(p.path), "primary"),
    ),
  );
}
function render() {
  if (!state) return;
  const openUsage = !state.practice && location.hash === "#usage";
  if (location.hash === "#usage") history.replaceState(null, "", "#installed");
  const links = [...document.querySelectorAll("nav a")];
  const marketNav = links.find((a) => a.hash === "#discover");
  marketNav.hidden = state.practice;
  const route = skillRoutes.has(location.hash) ? "#library" : location.hash;
  const current =
    links.find((a) => !a.hidden && a.hash === route) ||
    links.find((a) => a.hash === "#home");
  for (const a of links) {
    if (a === current) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  $("title").textContent = current.textContent;
  $("build").textContent = state.version;
  $("location").textContent = state.root;
  $("mode").textContent = state.practice ? "独立练习" : "本机管理";
  $("hero").hidden = true;
  page.replaceChildren();
  if (current.hash !== "#discover") market.target = null;
  switch (current.hash) {
    case "#discover":
      discoverView();
      break;
    case "#library":
      libraryView();
      if (openUsage) usageOverview();
      break;
    case "#bundles":
      bundlesView();
      break;
    case "#history":
      heading(
        "操作记录",
        "安装时的验证只代表当时的状态。撤销前系统会再次检查。",
      );
      records(state.records, panel());
      break;
    default:
      overview();
  }
}
$("reload").onclick = () =>
  reload()
    .then(() => notice("技能库、安装情况和记录已更新。"))
    .catch(error);
$("close").onclick = () => {
  if (!busy) modal.close();
};
modal.oncancel = (e) => {
  if (busy) e.preventDefault();
};
window.onhashchange = () => {
  notice("");
  render();
  window.scrollTo(0, 0);
};
reload().catch((e) => {
  page.textContent = "无法读取当前状态。";
  error(e);
});
