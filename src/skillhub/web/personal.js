"use strict";

const feelings = ["好用", "一般", "需要改造", "不推荐"];
const studyStages = ["待学习", "学习中", "已掌握", "准备改造"];
const noteTags = () =>
  [...new Set(state.catalog.items.flatMap((s) => s.personal?.tags || []))].sort(
    (a, b) => a.localeCompare(b, "zh-CN"),
  );
const noteTerms = ({ personal: p = {} }) =>
  [...(p.tags || []), p.note, p.example, p.opinion, p.stage].filter(Boolean);
function personalMatch(s, f) {
  const p = s.personal || {};
  if ((f.favorite && !p.favorite) || (f.tag && !p.tags?.includes(f.tag)))
    return false;
  if (f.stars && String(p.rating || 0) !== f.stars) return false;
  if (
    (f.stage && p.stage !== f.stage) ||
    (f.feeling && p.opinion !== f.feeling)
  )
    return false;
  return matchesUsage(s, f.frequency);
}
function updatePersonalView(item) {
  if ($("page").querySelector(".locTable")) render();
  const target = $("page").querySelector(".homeSelected");
  if (target?.dataset.item === item.id) {
    target.querySelector(".quickStar")?.replaceWith(quickStar(item));
    target.querySelector(".myFacts")?.replaceWith(personalFacts(item, true));
  }
}
async function savePersonal(item, changes) {
  const value = await api("personal-save", {
    item: item.id,
    revision: item.personal?.revision || 0,
    changes,
  });
  if (value.item !== item.id) throw Error("保存对象变化，请刷新。");
  item.personal = value.personal;
  const row = state.catalog.items.find((s) => s.id === item.id);
  if (row) {
    row.personal = value.personal;
    updatePersonalView(row);
  }
}
function quickStar(item) {
  const starred = !!item.personal?.favorite;
  const button = btn(
    starred ? "★" : "☆",
    async () => {
      button.disabled = true;
      try {
        await savePersonal(item, { favorite: !starred });
      } catch (e) {
        error(e);
      } finally {
        button.disabled = false;
      }
    },
    "quickStar",
  );
  button.title = (starred ? "取消收藏" : "收藏") + " " + item.name;
  button.setAttribute("aria-label", button.title);
  button.setAttribute("aria-pressed", String(starred));
  return button;
}
function personalFacts(item, compact = false) {
  const data = item.personal || {};
  const facts = box("myFacts");
  if (data.rating) facts.append(node("span", "★ " + data.rating, "myScore"));
  for (const tag of (data.tags || []).slice(0, compact ? 2 : 4))
    facts.append(node("span", tag, "myTag"));
  if (data.opinion) facts.append(node("span", data.opinion, "myTag"));
  if (!compact && data.stage) facts.append(node("span", data.stage, "myTag"));
  if (!compact && data.note) {
    const link = btn(
      data.note,
      () => studySkill(item, null, { tab: "notes" }),
      "noteExcerpt",
    );
    link.title = "编辑我的笔记";
    facts.append(link);
  }
  if (compact && item.usage?.days) facts.append(usageShortcut(item));
  return facts;
}
function personalPanel(item) {
  const p = item.personal || {};
  const panel = box("notebook");
  const legend = node(
    "small",
    "只保存在本机。所有指向这份原件的软链接共用笔记。",
    "noteHint",
  );
  const status = node("span", null, "noteStatus");
  status.setAttribute("role", "status");
  const star = btn(
    "",
    () => {
      starred = !starred;
      draw();
      dirty();
    },
    "starToggle",
  );
  const score = box("starScale");
  score.setAttribute("role", "group");
  score.setAttribute("aria-label", "星级");
  let starred = !!p.favorite,
    rating = p.rating || 0;
  const ratingButtons = [1, 2, 3, 4, 5].map((n) => {
    const b = btn(
      "★",
      () => {
        rating = n;
        draw();
        dirty();
      },
      "scoreButton",
    );
    b.title = n + " 星";
    b.setAttribute("aria-label", b.title);
    score.append(b);
    return b;
  });
  const unset = btn(
    "清空评分",
    () => {
      rating = 0;
      draw();
      dirty();
    },
    "quiet unrate",
  );
  score.append(unset);
  function draw() {
    star.textContent = starred ? "★ 已收藏" : "☆ 收藏";
    star.setAttribute("aria-pressed", String(starred));
    ratingButtons.forEach((b, i) => {
      b.classList.toggle("lit", i < rating);
      b.setAttribute("aria-pressed", String(rating === i + 1));
    });
    unset.disabled = !rating;
  }
  function dirty() {
    status.textContent = "有未保存的修改";
  }
  const form = box("noteFields");
  function select(name, values, value) {
    const container = box("noteField");
    form.append(container);
    return choice(
      container,
      name,
      [["", "未选择"], ...values.map((v) => [v, v])],
      value,
    );
  }
  const feeling = select("使用感受", feelings, p.opinion);
  const stage = select("学习状态", studyStages, p.stage);
  const holder = box("noteField noteFull");
  const tags = input(
    holder,
    "场景标签",
    "输入多个标签，用逗号分开",
    (p.tags || []).join("，"),
  );
  form.append(holder);
  const known = box("tagOptions");
  const values = () => [
    ...new Map(
      tags.value
        .split(/[,，、]/)
        .map((t) => t.trim())
        .filter(Boolean)
        .map((t) => [t.toLowerCase(), t]),
    ).values(),
  ];
  const allTags = [
    ...new Set([
      ...noteTags(),
      "写作",
      "开发",
      "学习",
      "项目管理",
      "数据分析",
      "效率工具",
    ]),
  ];
  for (const t of allTags) {
    const chip = btn(
      t,
      () => {
        const list = values(),
          i = list.findIndex((a) => a.toLowerCase() === t.toLowerCase());
        if (i >= 0) list.splice(i, 1);
        else list.push(t);
        tags.value = list.join("，");
        tick();
        dirty();
      },
      "tagChoice",
    );
    known.append(chip);
  }
  function tick() {
    const chosen = values().map((s) => s.toLowerCase());
    for (const b of known.children)
      b.setAttribute(
        "aria-pressed",
        String(chosen.includes(b.textContent.toLowerCase())),
      );
  }
  tags.oninput = tick;
  tick();
  holder.append(known);
  function memo(name, value, limit, hint, lines) {
    const label = node("label", name, "noteField noteFull");
    const text = node("textarea");
    text.maxLength = limit;
    text.value = value || "";
    text.rows = lines;
    text.setAttribute("aria-label", name);
    text.placeholder = hint;
    label.append(text);
    form.append(label);
    return text;
  }
  const note = memo(
    "使用备注",
    p.note,
    4000,
    "哪种任务最合适？效果如何？下次要注意什么？",
    3,
  );
  const example = memo(
    "调用示例",
    p.example,
    1600,
    "留一句下次可以直接使用的提示词",
    2,
  );
  form.addEventListener("input", dirty);
  const save = btn(
    "保存笔记",
    async () => {
      save.disabled = true;
      status.textContent = "保存中…";
      const data = {
        favorite: starred,
        rating,
        opinion: feeling.value,
        stage: stage.value,
        tags: values(),
        note: note.value,
        example: example.value,
      };
      try {
        await savePersonal(item, data);
        if (status.textContent === "保存中…")
          status.textContent = "笔记已保存到本机";
      } catch (e) {
        status.textContent = e.message;
      } finally {
        save.disabled = false;
      }
    },
    "primary",
  );
  draw();
  panel.append(
    box("rateLine", star, score),
    form,
    box("noteFoot", legend, status, save),
  );
  if (state.personalError) {
    panel.prepend(tip(state.personalError, true));
    save.disabled = true;
  }
  return panel;
}

const usageOptions = [
  ["recent", "近 7 天使用过"],
  ["used", "近 30 天使用过"],
  ["frequent", "近 30 天使用至少 10 天"],
  ["unknown", "近 30 天暂无使用记录"],
];
const usageHosts = ["codex", "claude-code", "workbuddy", "antigravity"];
function matchesUsage(s, f) {
  const u = s.usage;
  switch (f) {
    case "frequent":
      return u?.days >= 10;
    case "recent":
      return u?.weekDays > 0;
    case "used":
      return u?.days > 0;
    case "unknown":
      return !u?.days;
    default:
      return true;
  }
}
function sortPersonal(matches, order) {
  const recent = (s) => s.usage?.lastUsed || 0;
  matches.sort((a, b) => {
    if (order === "stars")
      return (b.personal?.rating || 0) - (a.personal?.rating || 0);
    if (order === "uses-desc" || order === "uses-asc") {
      const left = a.usage?.uses || 0;
      const right = b.usage?.uses || 0;
      // Records without a count stay at the end in either direction.
      if (Boolean(left) !== Boolean(right)) return left ? -1 : 1;
      const difference = order === "uses-desc" ? right - left : left - right;
      return difference || recent(b) - recent(a);
    }
    const days = (b.usage?.days || 0) - (a.usage?.days || 0);
    return order === "recent"
      ? recent(b) - recent(a)
      : days || recent(b) - recent(a);
  });
}
function usageTime(stamp) {
  return stamp
    ? new Date(stamp * 1000).toLocaleString("zh-CN", {
        month: "numeric",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "暂无记录";
}
function lastUsage(u) {
  if (u?.lastKind === "day") return u.lastDay.slice(5).replace("-", "/");
  return usageTime(u?.lastUsed);
}

function usageShortcut(item) {
  const u = item.usage;
  if (!u?.days) return node("small", "近 30 天暂无记录", "usageEmpty");
  const count = u.uses ? u.uses + " 次" : u.days + " 天";
  const button = btn(
    "",
    () => studySkill(item, null, { tab: "activity" }),
    "usageShortcut",
  );
  button.append(
    node("strong", "近 30 天使用 " + count),
    node("small", "最近使用 " + lastUsage(u)),
  );
  button.title = "查看这份 Skill 的使用统计";
  return button;
}
function usageOverview() {
  if (state.practice) return;
  show("全库使用统计", true);
  content.append(activityPanel());
}
function usageSettings(enabled, sources) {
  const options = node("details", null, "agentChoices");
  options.open = !enabled.length;
  options.append(node("summary", "选择记录来源"));
  const choose = checks(
    options,
    "读取哪些 Agent 的本机记录",
    usageHosts.map((a) => [a, agent(a)]),
    enabled.length ? enabled : usageHosts,
  );
  options.append(
    node(
      "p",
      "点击读取后，仅在本机分析近 30 天的记录。只保存匹配标识、时间和类型，不保存对话正文或工具参数。取消勾选后刷新会清除对应的统计缓存，原始日志和笔记保留。",
      "noteHint",
    ),
  );
  if (Object.values(sources).some((s) => s.receiver))
    options.append(
      node(
        "p",
        "若要停止接收 Codex 和 Claude Code 的新事件，请双击 ~/.local/share/skill-hub/receiver/停用本机调用记录.command，随后重开两个客户端。",
        "noteHint",
      ),
    );
  return { options, choose };
}

function usagePeriod(data, week) {
  const days = week ? data?.weekDays : data?.days;
  const uses = week ? data?.weekUses : data?.uses;
  const heading = box(
    "periodLabel",
    node("span", week ? "近 7 天" : "近 30 天"),
    days > 0 && node("small", "使用 " + days + " 天", "daysUsed"),
  );
  const card = box("usageMetric", heading);
  if (!data?.days) card.append(node("strong", "暂无记录", "emptyUsage"));
  else if (days && !uses)
    card.append(node("strong", "仅记录了使用天数", "emptyUsage"));
  else card.append(node("strong", "使用 " + uses + " 次", "usageCount"));
  return card;
}

function latestUsage(data) {
  return box(
    "usageMetric usageLatest",
    box(
      "periodLabel",
      node("span", "最近使用"),
      data?.lastAgent && node("small", agent(data.lastAgent)),
    ),
    node("strong", lastUsage(data), data?.lastUsed ? "" : "emptyUsage"),
  );
}

function usageByAgent(a, src, u) {
  const card = box("usageCard");
  const has = !!u?.days;
  const status = !src
    ? "未选择"
    : has
      ? "使用 " + u.days + " 天"
      : src.files
        ? "暂无使用记录"
        : "未找到本机记录";
  card.append(
    box(
      "sourceStatus",
      node("strong", agent(a)),
      badge(status, has ? "good" : "dim"),
    ),
  );
  if (!has) return card;
  if (u.uses) card.append(node("div", "使用 " + u.uses + " 次", "usageLine"));
  card.append(node("p", "最近使用 " + lastUsage(u), "noteHint"));
  return card;
}

function usageCoverage(sources) {
  const details = node("details", null, "agentChoices");
  details.append(node("summary", "统计范围与记录来源"));
  for (const [a, src] of Object.entries(sources)) {
    const coverage = [];
    if (src.receiver) {
      coverage.push(usageTime(src.since) + " 已配置接入");
      if (!src.received) coverage.push("等待新会话的首条记录");
    }
    if (src.limited) coverage.push("扫描范围有限");
    if (src.uncompressedOnly) coverage.push("未读压缩归档");
    if (src.skipped) coverage.push("跳过 " + src.skipped + " 条或文件");
    if (src.unmatched) coverage.push(src.unmatched + " 条无法唯一归属");
    if (coverage.length)
      details.append(
        node("p", agent(a) + " · " + coverage.join(" · "), "coverage"),
      );
  }
  return details.childElementCount > 1 ? details : null;
}

function activityPanel(item = null) {
  const panel = box("activityPanel");
  function paint() {
    panel.replaceChildren();
    const info = state.activity || {},
      sources = info.sources || {};
    const enabled = Object.keys(sources);
    const data = item ? item.usage : info.total;
    const status = node("span", null, "noteStatus");
    status.setAttribute("role", "status");
    // A single Skill never changes the list of sources for the whole library.
    if (item && !enabled.length) {
      panel.append(
        node("h3", "这份 Skill 暂无使用统计"),
        node(
          "p",
          "请先在「我的技能 → 全库使用统计」选择记录来源并读取。这里将显示这份 Skill 的使用次数和最近使用时间。",
          "usageExplain",
        ),
        btn("打开全库使用统计", usageOverview, "mini primary", "clock"),
      );
      return;
    }
    const settings = item ? null : usageSettings(enabled, sources);
    const refresh = btn(
      enabled.length ? "刷新统计" : "读取所选记录",
      async () => {
        const agents = settings ? settings.choose() : enabled;
        const removed = enabled.filter((a) => !agents.includes(a));
        if (!agents.length && !removed.length) {
          status.textContent = "请先选择 Agent。";
          return;
        }
        if (
          removed.length &&
          !window.confirm(
            "清除 " +
              removed.map(agent).join("、") +
              " 在 Skill Hub 的统计缓存？原始记录和笔记保留。已配置的本机事件接入需要单独停用。",
          )
        )
          return;
        refresh.disabled = true;
        const owner = state;
        status.textContent = "正在读取本机记录…";
        try {
          const result = await api("usage-refresh", { agents, consent: true });
          if (owner !== state) return;
          state.activity = result.activity;
          for (const row of state.catalog.items)
            row.usage = result.usage[row.id] || null;
          if (item) item.usage = result.usage[item.id] || null;
          if (page.querySelector(".locTable")) render();
          else if (item) updatePersonalView(item);
          if (panel.isConnected) paint();
        } catch (e) {
          status.textContent = e.message;
        } finally {
          refresh.disabled = false;
        }
      },
      "mini primary",
      "refresh",
    );
    const title = item ? "这份 Skill 的使用情况" : "全部 Skill 的使用情况";
    if (item)
      refresh.title = "刷新已选 Agent 的本机记录，此处只显示这份 Skill 的结果";
    panel.append(
      box(
        "usageHead",
        node("h3", title),
        status,
        info.at && node("small", "更新于 " + usageTime(info.at), "noteHint"),
        refresh,
      ),
    );
    if (!enabled.length) {
      panel.append(
        node("p", "选择要查看的 Agent，再读取本机记录。"),
        settings.options,
      );
      return;
    }
    panel.append(
      box(
        "usageMetrics",
        usagePeriod(data, true),
        usagePeriod(data, false),
        latestUsage(data),
      ),
      node("h4", "各 Agent 的使用情况 · 近 30 天", "usageSourcesTitle"),
      box(
        "usageCards",
        ...usageHosts.map((a) =>
          usageByAgent(a, sources[a], item ? data?.agents[a] : sources[a]),
        ),
      ),
    );
    if (!item) {
      const coverage = usageCoverage(sources);
      panel.append(settings.options);
      if (coverage) panel.append(coverage);
      const popular = state.catalog.items.filter((s) => s.usage?.days);
      sortPersonal(popular, "days");
      if (popular.length) {
        const top = box("usageRank", node("h3", "近 30 天常用 Skill"));
        for (const s of popular.slice(0, 10)) {
          const line = btn(
            "",
            () =>
              studySkill(s, null, {
                tab: "activity",
                back: usageOverview,
                backLabel: "返回全库使用统计",
              }),
            "rankRow",
          );
          line.append(
            box(
              "rankName",
              node("strong", s.name),
              node("small", localPath(s.source)),
            ),
            node("span", Object.keys(s.usage.agents).map(agent).join("、")),
            node("b", "使用 " + s.usage.days + " 天"),
          );
          top.append(line);
        }
        panel.append(top);
      }
    }
  }
  paint();
  return panel;
}
