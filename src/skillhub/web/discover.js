"use strict";
// Reading, downloading and installing are separate user actions.
const market = {
  provider: "camp",
  query: "",
  items: null,
  shownQuery: "",
  target: null,
  camp: null,
  filters: {},
  skipped: 0,
};
// Re-enable both showcase tabs and the submission entry together.
const SHOWCASE_VISIBLE = false;
const catalogs = {
  camp: { title: "训练营开源", example: "筛选名称或学习内容" },
  ...(SHOWCASE_VISIBLE
    ? {
        curated: { title: "讲师严选", example: "筛选作品、作者或推荐理由" },
        community: { title: "学员共创", example: "筛选作品、作者或用途" },
      }
    : {}),
  tencent: {
    title: "腾讯 SkillHub",
    site: "https://skillhub.cn/",
    example: "搜周报、会议纪要，或粘贴公开链接",
    metric: "下载",
  },
  skills: {
    title: "skills.sh",
    site: "https://skills.sh/",
    example: "搜 pdf、react，或粘贴公开链接",
    metric: "安装",
  },
  github: {
    title: "GitHub",
    site: "https://github.com/topics/agent-skills",
    example: "输入关键词、作者/仓库，或粘贴公开链接",
    metric: "星标",
  },
};
const samples = {
  tencent: {
    provider: "tencent",
    name: "find-skills",
    origin: "默认来源 · find-skills",
    description: "了解用关键词查找技能的方法。",
    url: "https://skillhub.cn/skills/find-skills",
  },
  skills: {
    provider: "skills",
    name: "pdf",
    origin: "anthropics/skills",
    description: "提取 PDF 文字、合并文件、填写表单。",
    url: "https://skills.sh/anthropics/skills/pdf",
  },
  github: {
    provider: "github",
    name: "skill-engineering",
    origin: "wukongai/skill-engineering",
    description: "学习如何编写、体检和改进 Skill。",
    url: "https://github.com/wukongai/skill-engineering/tree/main/skills/skill-engineering",
  },
};
function marketLink(url, title) {
  const a = node("a", title, "marketLink");
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  a.referrerPolicy = "no-referrer";
  a.append(icon("outward"));
  return a;
}
function openMarket(path = null) {
  market.target = path;
  go("discover");
}
function marketRef(entry) {
  return {
    url: entry.url,
    folder: entry.folder,
    digest: entry.digest,
    expected:
      entry.provider === "tencent"
        ? entry.digest
          ? entry.published
          : entry.version
        : undefined,
  };
}
function getProvider(url) {
  return url.startsWith("https://skillhub.cn/")
    ? "tencent"
    : url.startsWith("https://skills.sh/")
      ? "skills"
      : "github";
}
function marketCard(entry) {
  const provider = entry.provider || getProvider(entry.url),
    meta = catalogs[provider];
  const origin = entry.origin || entry.url.split("/").slice(3).join("/");
  const top = box("marketCardTop", badge(meta.title, "source-" + provider));
  if (entry.count != null)
    top.append(
      node("small", entry.count.toLocaleString("zh-CN") + " " + meta.metric),
    );
  if (entry.version) top.append(node("small", entry.version));
  const name = node("h3", entry.name);
  const check = submit(
    "查看详情",
    () => api("market-preview", marketRef(entry)),
    (detail) => marketPreview(detail, entry),
    "mini",
  );
  const firstParty = market.provider === "camp";
  const link = marketLink(entry.url, firstParty ? "查看源码" : origin);
  if (firstParty) link.title = origin;
  if (SHOWCASE_VISIBLE && entry.section === "community" && entry.reason)
    top.append(
      badge(
        market.provider === "curated" ? "学员共创" : "讲师严选",
        "recommended",
      ),
    );
  const info = box("marketBody", top, name);
  if (entry.author)
    info.append(node("span", "作者 · " + entry.author, "campAuthor"));
  if (entry.description) info.append(node("p", entry.description));
  if (entry.reason)
    info.append(
      box("campReason", node("strong", "推荐理由"), node("span", entry.reason)),
    );
  if (!firstParty) {
    info.append(link);
    if (entry.folder && entry.folder !== ".")
      info.append(node("code", entry.folder));
  }
  const matching = state.catalog.items.filter(
    (s) =>
      s.listing === entry.url &&
      (!s.folder || s.folder === entry.folder || !entry.folder),
  );
  if (
    matching.length === 1 &&
    matching[0].available &&
    (entry.folder || provider !== "github")
  )
    info.append(node("small", "已下载过此来源，可核对版本。", "alreadySaved"));
  return box("marketCard", info, box("marketTools", check, firstParty && link));
}
function drawMarketResults(container) {
  container.replaceChildren();
  const example = market.items === null;
  const list = market.items || [samples[market.provider]];
  container.append(
    node(
      "h3",
      example
        ? "公开示例"
        : "“" + market.shownQuery + "” · " + list.length + " 条结果",
      "marketTitle",
    ),
  );
  if (market.skipped)
    container.append(
      node("p", "重复或无法核对来源的条目已略过。可到原站查看。", "marketNote"),
    );
  if (!list.length) {
    container.append(
      box(
        "empty marketEmpty",
        node("h3", "没找到匹配的 Skill"),
        node("p", "换个关键词或来源，也可以直接粘贴公开链接。"),
      ),
    );
    return;
  }
  container.append(box("marketGrid", ...list.map(marketCard)));
}

function postWork(seed = {}) {
  show("学员共创 · 准备投稿");
  content.append(
    tip("只填写你有权分享的公开作品。资料在本机生成，请自行交给讲师审核。"),
  );
  const url = input(
    content,
    "公开作品链接",
    "GitHub 仓库或作品链接",
    seed.url || "",
  );
  const folder = input(
    content,
    "Skill 目录（可选）",
    "例如 skills/notes，仓库根目录留空",
    seed.folder || "",
  );
  content.append(
    node(
      "p",
      "支持 GitHub 默认分支、skills.sh 和含作者的腾讯 SkillHub 链接。请勿填写本机路径或密钥。",
      "marketNote",
    ),
  );
  const author = input(
    content,
    "公开署名",
    "你希望在作品上展示的昵称",
    seed.author || "",
  );
  const description = input(
    content,
    "作品简介",
    "它能帮谁完成什么任务？",
    seed.description || "",
  );
  url.maxLength = 400;
  folder.maxLength = 240;
  author.maxLength = 64;
  description.maxLength = 240;
  const preview = submit(
    "生成投稿资料",
    () =>
      api("market-draft", {
        url: url.value.trim(),
        folder: folder.value.trim(),
        author: author.value.trim(),
        description: description.value.trim(),
      }),
    ({ draft }) => {
      if (!modal.open || !preview.isConnected) return;
      const item = draft.item;
      show("核对投稿资料");
      const text = JSON.stringify(draft, null, 2);
      const panel = box(
        "marketSummary",
        info(item.author, item.description),
        marketLink(item.url, item.url),
        node(
          "code",
          item.folder === "." ? "仓库根目录" : item.folder,
          "realPath",
        ),
      );
      const file = node("a", "保存投稿文件", "button");
      file.download = "skill-submission.json";
      file.href =
        "data:application/json;charset=utf-8," + encodeURIComponent(text);
      const status = node("p", "", "marketNote");
      status.setAttribute("role", "status");
      const body = node("details", null, "marketFiles");
      const data = node("textarea", null, "submissionData");
      data.value = text;
      data.readOnly = true;
      data.rows = 10;
      data.setAttribute("aria-label", "投稿资料原文");
      body.append(node("summary", "查看投稿文件内容"), data);
      const copy = btn(
        "复制投稿资料",
        async () => {
          try {
            await navigator.clipboard.writeText(text);
            status.textContent = "已复制。请发给讲师审核，尚未提交。";
          } catch {
            body.open = true;
            data.focus();
            data.select();
            status.textContent = "请手动复制已选中的资料。";
          }
        },
        "primary",
      );
      content.append(
        panel,
        tip(
          "核对后将文件或复制的资料发给讲师。尚未联网核实作品，也未上传或上架。",
        ),
        body,
        actions(
          btn(
            "返回修改",
            () =>
              postWork({
                ...item,
                folder: item.folder === "." ? "" : item.folder,
              }),
            "quiet",
          ),
          file,
          copy,
        ),
        status,
      );
    },
  );
  content.append(
    actions(
      btn("取消", () => modal.close(), "quiet"),
      preview,
    ),
  );
}

const channels = {
  camp: {
    description: "课程配套的开源工具，可下载学习或安装到 Agent。",
    empty: "训练营暂未上架 Skill",
    hint: "可以在其他来源中查找。",
    members: (data) => data.items,
  },
  curated: {
    description: "讲师挑选的作品，附原作者和推荐理由。",
    empty: "讲师暂未发布推荐",
    hint: "发布后可在这里查看推荐理由和原始作品。",
    members: (data) => data.showcase.filter((item) => item.reason),
  },
  community: {
    description: "由训练营学员创作，经讲师审核后展示。",
    empty: "暂时没有上架的学员作品",
    hint: "有自己的作品？点“我要投稿”，把资料交给讲师。",
    members: (data) =>
      data.showcase.filter((item) => item.section === "community"),
  },
};

function campView(tabs, results) {
  const key = market.provider;
  const channel = channels[key];
  const label = catalogs[key].title;
  const field = node("input");
  field.type = "search";
  field.setAttribute(
    "aria-label",
    key === "camp" ? "筛选训练营 Skill" : "筛选" + label,
  );
  field.placeholder = catalogs[key].example;
  field.value = market.filters[key] || "";
  const note = node("small", "", "marketNote");
  function draw() {
    if (!market.camp) return;
    const data = market.camp;
    const items = channel.members(data);
    const query = field.value.trim().toLowerCase();
    const list = items.filter((row) =>
      [row.name, row.description, row.origin, row.author, row.reason].some(
        (value) => value && value.toLowerCase().includes(query),
      ),
    );
    const offline = data.mode === "bundled";
    const pending = key !== "camp" && offline;
    note.textContent = offline
      ? "内置目录 · 刷新云端可查看最新发布"
      : key === "camp" && data.mode === "verified"
        ? "已联网核对课程仓库"
        : "已刷新云端目录";
    const title = box(
      "campHeading",
      node(
        "h3",
        pending ? label : label + " · " + list.length + " 个 Skill",
        "marketTitle",
      ),
      !pending && note,
    );
    results.replaceChildren(title);
    if (list.length) {
      results.append(box("marketGrid", ...list.map(marketCard)));
      return;
    }
    results.append(
      box(
        "empty marketEmpty",
        node(
          "h3",
          items.length
            ? "没有符合条件的 Skill"
            : pending
              ? "尚未读取" + label + "目录"
              : channel.empty,
        ),
        node(
          "p",
          items.length
            ? "换个关键词或清空筛选。"
            : pending
              ? "点“刷新云端”查看讲师已发布的内容。"
              : channel.hint,
        ),
      ),
    );
  }
  field.oninput = () => {
    market.filters[key] = field.value;
    draw();
  };
  const update = btn("刷新云端", () => load(true), "mini", "refresh");
  async function load(refresh) {
    if (update.disabled) return;
    update.disabled = true;
    notice("");
    if (refresh) update.textContent = "正在刷新…";
    try {
      const data = await api("market-camp", { refresh });
      if (!results.isConnected) return;
      market.camp = data;
      draw();
    } catch (err) {
      if (!results.isConnected) return;
      notice(err.message + (market.camp ? " 仍显示上次的目录。" : ""), true);
    } finally {
      update.disabled = false;
      update.replaceChildren(icon("refresh"), "刷新云端");
    }
  }
  page.append(
    box(
      "marketBox",
      box("marketBar", tabs, update),
      box(
        "campQuery",
        field,
        key === "community" &&
          btn("我要投稿", () => postWork(), "primary", "plus"),
      ),
      node("p", channel.description, "marketNote"),
    ),
    results,
  );
  if (market.camp) draw();
  else load(false);
}

function discoverView() {
  page.replaceChildren();
  heading(
    "找 Skill",
    "下载到技能库后可以离线阅读。要在 Agent 中使用，请安装到它的全局或项目技能目录。",
  );
  if (market.target)
    page.append(
      box(
        "marketTarget",
        node("span", "安装时使用项目　" + market.target),
        btn(
          "取消预选",
          () => {
            market.target = null;
            discoverView();
          },
          "quiet mini",
        ),
      ),
    );
  const results = box("marketResults");
  results.setAttribute("aria-live", "polite");
  const meta = catalogs[market.provider];
  const tabs = box("marketTabs");
  for (const [key, site] of Object.entries(catalogs)) {
    const b = btn(site.title, () => {
      if (key === market.provider) return;
      notice("");
      market.provider = key;
      market.items = null;
      market.skipped = 0;
      discoverView();
    });
    b.setAttribute("aria-pressed", String(market.provider === key));
    tabs.append(b);
  }
  if (channels[market.provider]) return campView(tabs, results);
  const field = node("input");
  field.type = "search";
  field.value = market.query;
  field.maxLength = 400;
  field.setAttribute("aria-label", "搜索公开 Skill 或粘贴链接");
  field.placeholder = meta.example;
  field.autocomplete = "off";
  field.oninput = () => {
    market.query = field.value;
  };
  const form = node("form", null, "marketQuery");
  const runSearch = node("button", "搜索", "primary");
  runSearch.type = "submit";
  runSearch.prepend(icon("find"));
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (busy || runSearch.disabled) return;
    const query = field.value.trim();
    market.query = query;
    if (!query) {
      field.focus();
      return;
    }
    notice("");
    runSearch.disabled = true;
    field.readOnly = true;
    results.replaceChildren(
      node(
        "p",
        query.includes("/")
          ? "正在核对公开链接…"
          : "正在搜索 " + meta.title + "…",
        "marketTitle",
      ),
    );
    try {
      const found = await api("market-search", {
        query,
        provider: market.provider,
      });
      if (!form.isConnected) return;
      market.items = found.items;
      market.shownQuery = query;
      market.skipped = found.skipped || 0;
      drawMarketResults(results);
      if (found.direct) {
        const first = found.items[0];
        await run(
          runSearch,
          () => api("market-preview", { url: first.url }),
          marketPreview,
        );
      }
    } catch (err) {
      if (form.isConnected)
        results.replaceChildren(
          box(
            "marketEmpty",
            tip(err.message, true),
            marketLink(meta.site, "前往 " + meta.title),
          ),
        );
    } finally {
      runSearch.disabled = false;
      field.readOnly = false;
    }
  };
  form.append(field, runSearch);
  page.append(
    box(
      "marketBox",
      box("marketBar", tabs, marketLink(meta.site, "打开原站")),
      form,
      node(
        "p",
        "关键词只发给 " + meta.title + "。粘贴链接时自动识别来源。",
        "marketNote",
      ),
    ),
  );
  page.append(results);
  drawMarketResults(results);
}
function marketPreview(detail, entry = null) {
  if (detail.folders) {
    show("选择仓库里的 Skill", true);
    content.append(
      marketLink(detail.url, detail.url),
      node(
        "p",
        "找到 " + detail.folders.length + " 个目录。请点选要核对的那一个。",
        "marketNote",
      ),
    );
    const search = input(content, "筛选目录", "输入 Skill 名称");
    const choices = box("marketFolders");
    function filter() {
      const names = detail.folders.filter((v) =>
        v.toLowerCase().includes(search.value.toLowerCase().trim()),
      );
      choices.replaceChildren(
        ...names.map((folder) =>
          submit(
            folder === "." ? "仓库根目录" : folder,
            () =>
              api("market-preview", {
                url: detail.url,
                digest: detail.digest,
                folder,
              }),
            marketPreview,
            "folderRow",
          ),
        ),
      );
      if (!names.length)
        choices.append(node("p", "没有匹配目录，请换个关键词。"));
    }
    search.oninput = filter;
    filter();
    content.append(choices);
    return;
  }
  show("核对 Skill · " + detail.name, true);
  const ref = marketRef(detail);
  const description = box(
    "marketSummary",
    box(
      "marketCardTop",
      badge(catalogs[detail.provider].title),
      node(
        "span",
        detail.version ? "声明版本 " + detail.version : "未声明版本",
      ),
      box("previewActions", healthButton({ preview: detail }, "安装前体检")),
    ),
    marketLink(detail.url, detail.url),
  );
  if (entry?.author) {
    description.append(node("span", "作者 · " + entry.author, "campAuthor"));
    if (entry.reason)
      description.append(
        box(
          "campReason",
          node("strong", "推荐理由"),
          node("span", entry.reason),
        ),
      );
  }
  if (detail.provider === "tencent") {
    const id = detail.url.split("/skills/")[1];
    description.append(
      node(
        "span",
        (id.includes("/") ? "@" + id : "默认来源 · " + id) +
          (detail.published
            ? "　发布版本 " + detail.published
            : "　未提供包版本"),
      ),
    );
  }
  if (detail.provider === "github")
    description.append(node("code", "所选目录　" + detail.folder, "realPath"));
  if (detail.provider === "skills" && detail.repository)
    description.append(
      marketLink(
        "https://github.com/" + detail.repository,
        detail.repository + "  ·  " + detail.folder,
      ),
    );
  const files = node("details", null, "marketFiles");
  files.append(
    node("summary", "查看 " + detail.files.length + " 个文件和 SHA-256 校验值"),
    node("pre", detail.files.join("\n") + "\n\nSHA-256  " + detail.digest),
  );
  content.append(
    description,
    files,
    node("strong", "SKILL.md"),
    node("pre", detail.markdown, "marketReadme"),
  );
  const local =
    detail.existing &&
    state.catalog.items.find(
      (s) => s.key === detail.existing || s.keys.includes(detail.existing),
    );
  if (local) {
    content.append(
      tip(
        "这份 Skill 已下载到技能库。阅读和安装使用本机副本，请先核对本机修改。",
      ),
      node("code", local.source, "realPath"),
      actions(
        btn("查看与学习", () => studySkill(local, market.target)),
        installManager(local, { project: market.target }),
        healthButton({ item: local }, "体检本机副本", ""),
      ),
    );
    return;
  }
  const key = input(content, "保存名称", "输入一个未使用的名称", detail.name);
  const conflict = state.catalog.items.find((s) => s.name === detail.name);
  if (conflict)
    content.append(
      tip(
        "本机有同名 Skill。请先核对现有路径。需要保留两份时请换一个名称。",
        true,
      ),
      btn("查看本机同名 Skill", () => inspectPaths(conflict), "mini"),
    );
  content.append(
    node(
      "p",
      "请核对来源和脚本。下载会在本机保存一份副本，原有安装保持不变。",
      "marketNote",
    ),
  );
  function save(install) {
    const b = submit(
      install ? "下载并安装到 Agent 目录" : "下载到技能库",
      () => api("market-import", { ...ref, key: key.value.trim() }),
      ({ item }) => {
        const target = market.target;
        resetLibraryFilters({ q: item.key, scope: "none" });
        const message = install
          ? " 已下载。请核对 Agent 的安装路径。"
          : " 已下载到技能库。未新增安装。";
        finish("downloads", item.key + message, () => {
          const selected = state.catalog.items.find(
            (s) => s.source === item.source && s.keys.includes(item.key),
          );
          if (!selected) return notice("已下载，请刷新后核对本机文件。", true);
          if (install) singleDialog(selected, target);
          else studySkill(selected, target, { downloaded: true });
        });
      },
      install ? "primary" : "",
    );
    const help = node(
      "small",
      install
        ? "选择全局或项目目录，确认后才创建软链接。"
        : "仅保存在本机，供阅读学习。",
    );
    help.id = install ? "installHint" : "learnHint";
    b.setAttribute("aria-describedby", help.id);
    return box("downloadChoice", b, help);
  }
  content.append(box("decisionBar downloadChoices", save(false), save(true)));
}
