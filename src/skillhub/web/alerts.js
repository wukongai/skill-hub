"use strict";

// Full category names and guidance belong to the installation check dialog.
const alertKinds = {
  broken: [
    "断链",
    "条",
    "fault",
    "找回链接目标",
    "这个安装位置找不到原文件，其他位置可能仍能用。",
    "打开所在目录，核对软链接原目标和磁盘是否已连接。先找回原件，再决定是否需要改链接。",
    "重新检查，确认该路径不再报断链，并在“查看路径”核对它指向的原件。",
  ],
  invalid: [
    "缺少主文件",
    "处",
    "fault",
    "检查 SKILL.md",
    "目录存在，第一层没有可用的 SKILL.md。",
    "按下方提示核对目录层级和来源。已有内容先备份，多处共用同一目标只需修复一次。",
    "重新检查，确认主文件可读，再到“查看与学习”核对原文。",
  ],
  source: [
    "原件不可用",
    "份",
    "fault",
    "定位原文件",
    "技能库找不到已登记的主文件，共用它的安装可能受影响。",
    "核对原目录与备份。优先恢复原路径下的完整 Skill，保留已有文件和链接。",
    "重新检查原件和断链两类结果，再打开源文件夹核对内容。",
  ],
  not_directory: [
    "路径类型异常",
    "处",
    "fault",
    "检查目录层级",
    "这个安装位置指向文件或其他非目录对象。",
    "打开所在目录，先保留现有文件。核对安装路径应指向包含 SKILL.md 的文件夹。",
    "重新检查该路径，确认能识别出对应 Skill。",
  ],
  security: ["安全风险", "个", "unknown"],
  overlap: [
    "安装重叠",
    "个",
    "note",
    "判断是否保留",
    "同一 Agent 在全局和项目共用一份原件，通常可以保留。",
    "点“查看重叠位置”。保留真源、全局安装和仍有依赖的链接。只在需要精简时核对标出的项目软链接。",
    "团队和自动化还依赖项目链接时可保持现状。数量无需归零。",
  ],
  collision: [
    "同名不同来源",
    "组",
    "note",
    "对比版本和用途",
    "同一安装名指向多个目录，各自维护可能出现版本差异。",
    "点“查看安装范围”和“版本记录”对照使用者和版本。用途不同可分别保留。准备统一时先确定要维护的真源。",
    "已检查文件仅含 SKILL.md 和已有的 skill.contract.yaml。还需单独核对脚本和资源。",
  ],
  project: [
    "项目不可用",
    "个",
    "warn",
    "核对项目位置",
    "旧路径暂时不能作为安装目标，项目记录仍保留。",
    "先核对下方的旧路径。项目已搬迁时，可添加新的项目根目录。",
    "恢复原路径后重新检查。另存新目录只增加检查范围，旧记录和安装不会自动迁移。",
  ],
  folder: [
    "目录无法检查",
    "处",
    "warn",
    "查明跳过原因",
    "以下目录未纳入本次统计，里面是否有安装仍未知。",
    "按下方原因核对目录、软链接或当前用户的读取权限。不要为了消除提示删除链接。",
    "重新检查后，在“检测范围”确认对应 Agent 目录显示“已检查”。",
  ],
  unreadable: [
    "路径不可读",
    "处",
    "warn",
    "检查访问权限",
    "无法读取路径，暂时无法判断链接是否失效。",
    "检查磁盘是否在线、目标是否可访问，以及当前用户是否有读取权限。先保留现状。",
    "恢复访问后重新检查，再按新的结果处理。",
  ],
  outside: [
    "超出范围",
    "处",
    "warn",
    "切换检查环境",
    "目标位于当前环境允许检查的范围之外，已跳过。",
    "在原件所属的个人工作台核对路径。练习环境只检查示例目录。",
    "在对应环境的“检测范围”确认覆盖情况。",
  ],
  observation: [
    "调用记录不可读",
    "项",
    "warn",
    "检查记录来源",
    "安装仍可检查，缺少记录时无法确认 Agent 是否识别它。",
    "核对对应 Agent 的记录文件是否存在、格式是否可读以及读取权限。无需重新安装。",
    "重新检查后到“查看路径”核对 Agent 记录。",
  ],
  other: [
    "其他路径异常",
    "处",
    "warn",
    "核对路径",
    "当前检查没有足够信息确认该位置的状态。",
    "先在文件管理器核对路径与访问权限，保留原文件和链接。",
    "重新检查，若仍异常请保留记录和路径，交给维护者核对。",
  ],
};

function securityAdvice(key, local, partial) {
  const plans = {
    blocked: [
      "暂停使用并复检",
      "命中了安全阻断规则，需要人工判断。",
      "已安装的先暂停使用，未安装的先暂缓安装。点“复检并查看原因”，按文件和行号核对触发原因，再在副本里调整。",
      "重新体检，核实相关行为与数据去向符合预期后再决定是否使用。",
    ],
    review: [
      "人工复查提醒",
      "有需人工确认的安全提醒，未计入风险信号。",
      "点“复检并查看提醒”，对照原文检查所需权限、外部地址和数据用途。用途不明时先暂停使用。",
      "确认每项提醒都有合理解释。改动后重新体检。",
    ],
    failed: [
      "重试体检",
      "体检未完成，这些原件还没有有效结论。",
      "先确认原文件可读和本机工具可用，再点“重试体检”。仍失败可请 Agent 体检。",
      "以重新取得的结果为准，失败项不计作通过。",
    ],
    unchecked: [
      "先选一份体检",
      "这些原件没有当前版本的体检结果。",
      "先选准备使用的 Skill 点“体检”。也可点“体检未完成项”，确认范围后分批检查。",
      "看已查数量，再分别处理风险信号、需复查和失败项。",
    ],
    clear: partial
      ? [
          "核对未覆盖项",
          "已扫描内容未命中规则，仍有文件未覆盖。",
          "展开原件查看未覆盖的脚本和资源，必要时请维护者复核。",
          "核对遗漏内容后再决定是否使用。修改后需重新体检。",
        ]
      : [
          "确认检查范围",
          "已扫描内容未命中安全规则。",
          "核对原件来源、用途及所需权限，按实际需要决定是否使用。",
          "静态检查无法保证运行安全。更新文件后重新体检。",
        ],
  };
  const [action, reason, next, verify] = plans[key];
  if (!local)
    return {
      action: "请 Agent 体检",
      reason,
      next: "点“请 Agent 体检”，核对并复制请求，发给已启用 Skill Engineering 的 Agent。",
      verify: "在 Agent 对话中查看报告，外部结果不会自动计入这里。",
    };
  return { action, reason, next, verify };
}

function checkGuide(plan) {
  const section = box("checkGuide");
  for (const [title, body] of [
    ["影响", plan.reason],
    ["怎么做", plan.next],
    ["如何确认", plan.verify],
  ])
    section.append(node("strong", title), node("span", body));
  return section;
}

function compareSources(items) {
  const hashes = items.map((s) => s?.version?.digest);
  if (hashes.length < 2 || hashes.some((x) => !x))
    return "缺少文件摘要，无法比较";
  return new Set(hashes).size === 1 ? "已检查文件相同" : "已检查文件不同";
}

const securityOrder = ["blocked", "review", "failed", "unchecked", "clear"];

function alertModel(data, issues = installationIssues(data)) {
  const groups = Object.fromEntries(
    Object.keys(alertKinds).map((key) => [key, []]),
  );
  for (const row of issues) (groups[row.code] || groups.other).push(row);
  const health = {
    blocked: [],
    review: [],
    clear: [],
    failed: [],
    unchecked: [],
    checked: 0,
    partial: 0,
  };
  let links = 0;
  for (const item of data.catalog.items) {
    links += item.entries.filter((e) => e.kind === "symlink").length;
    if (item.entries.some((e) => e.scope === "project" && e.overlap))
      groups.overlap.push(item);
    if (!item.available) continue;
    const check = data.security_checks?.[item.id];
    const status =
      check &&
      check.version === item.version.digest &&
      ["blocked", "review", "clear", "failed"].includes(check.status)
        ? check.status
        : "unchecked";
    health[status].push(item);
    if (status !== "unchecked" && status !== "failed") {
      health.checked++;
      if (check.partial) health.partial++;
    }
  }
  return { groups, health, overlap: groups.overlap, links };
}
// A partial scan with no hits must not look like an all-clear in the library.
function securitySummary(health, value) {
  if (!health.checked) return value;
  if (health.blocked.length) return String(health.blocked.length);
  if (health.review.length) return "需复查";
  if (health.failed.length || health.unchecked.length || health.partial)
    return "未查全";
  return "0";
}

function alertCards(model, practice, keep, local = true) {
  const { groups, health: h } = model;
  const cards = [];
  for (const [
    key,
    [title, unit, tone, caption, reason, next, verify],
  ] of Object.entries(alertKinds)) {
    if (key === "security") {
      if (practice) continue;
      const first = securityOrder.find((k) => h[k].length);
      const total = h.checked + h.unchecked.length + h.failed.length;
      const pending = h.unchecked.length || h.failed.length;
      const plan = first
        ? securityAdvice(first, local, h.partial > 0)
        : { action: "暂无可查原件", reason: "还没有可读的原件。" };
      const value = h.checked
        ? h.blocked.length + " 个"
        : !total
          ? "暂无原件"
          : h.failed.length
            ? "未完成"
            : "未体检";
      const status = h.blocked.length
        ? "fault"
        : h.review.length || h.failed.length || h.partial
          ? "warn"
          : !h.checked || pending
            ? "unknown"
            : "normal";
      const sub = h.checked
        ? [
            "已查 " + h.checked + "/" + total,
            h.review.length && "需复查 " + h.review.length,
            h.failed.length && "失败 " + h.failed.length,
            h.partial && "部分覆盖 " + h.partial,
          ]
            .filter(Boolean)
            .join(" · ")
        : plan.action;
      cards.push({
        key,
        title,
        status,
        value,
        summary: securitySummary(h, value),
        sub,
        ...plan,
      });
      continue;
    }
    const count = groups[key].length;
    if (
      !count &&
      key !== keep &&
      !["broken", "invalid", "overlap"].includes(key)
    )
      continue;
    const action = count ? caption : "无需处理";
    cards.push({
      key,
      title,
      status: count ? tone : "normal",
      value: count + " " + unit,
      summary: String(count),
      sub: action,
      action,
      reason,
      next,
      verify,
    });
  }
  return cards;
}

const shortAlertNames = {
  invalid: "缺主文件",
  source: "原件异常",
  not_directory: "非目录",
  collision: "同名多源",
  project: "项目异常",
  folder: "目录未查",
  unreadable: "无法读取",
  observation: "记录未读",
  other: "路径异常",
};

function alertsStrip() {
  const bar = box("libraryAlerts");
  bar.setAttribute("aria-label", "全库安装检查");
  bar.setAttribute("role", "group");
  bar.append(btn("安装检查", () => viewCoverage(), "alertOpen", "scan"));
  for (const c of alertCards(
    alertModel(state),
    state.practice,
    undefined,
    state.local_audit,
  )) {
    const b = btn("", () => viewCoverage(c.key), "alertChip " + c.status);
    const label = shortAlertNames[c.key] || c.title;
    b.append(node("span", label), node("strong", c.summary));
    b.setAttribute("aria-haspopup", "dialog");
    if (label !== c.title) b.setAttribute("aria-description", c.title);
    if (c.key !== "security") b.setAttribute("aria-label", label + " " + c.value);
    bar.append(b);
  }
  return bar;
}
let groupInFlight = false;
function rememberChecks(checks) {
  if (checks) Object.assign((state.security_checks ??= {}), checks);
  modal.querySelector(".alertGrid")?.dispatchEvent(new Event("checksupdated"));
  const bar = page.querySelector(".libraryAlerts");
  if (bar) bar.replaceWith(alertsStrip());
}
function alertRows(container, rows, renderRow, label, filter = "") {
  const list = box("alertRows");
  const query = node("input");
  query.type = "search";
  query.placeholder =
    label === "同名不同来源" || container.classList.contains("securityList")
      ? "搜索名称或路径"
      : "搜索名称、Agent 或路径";
  query.setAttribute("aria-label", "筛选" + label);
  query.value = filter;
  if (rows.length > 6 || filter) container.append(query);
  container.append(list);
  function draw() {
    const term = query.value.trim().toLowerCase();
    const found = rows.filter(
      (x) =>
        !term ||
        [x.name, x.path, x.detail, x.source].some((t) =>
          t?.toLowerCase().includes(term),
        ),
    );
    list.replaceChildren();
    let shown = 0;
    function more() {
      const end = Math.min(shown + 24, found.length);
      for (const row of found.slice(shown, end)) list.append(renderRow(row));
      shown = end;
      if (shown < found.length) {
        const next = btn(
          "显示更多 · 还有 " + (found.length - shown) + " 项",
          () => {
            next.remove();
            more();
          },
          "mini",
        );
        list.append(next);
      }
    }
    more();
    if (!found.length)
      list.append(
        node(
          "p",
          rows.length && term
            ? "当前筛选没有匹配结果。"
            : "本次检查未发现此类问题。",
          "helpLine",
        ),
      );
  }
  query.oninput = draw;
  draw();
}
function alertAdvice(entry, shared = 1) {
  if (entry?.status === "broken") {
    return entry.main_link
      ? [
          "SKILL.md 的软链接失效",
          "打开所在目录，核对 SKILL.md 指向的文件。从备份恢复主文件，或把链接改到正确的文件。",
        ]
      : [
          "安装软链接失效",
          "打开所在目录核对软链接。若原件已移动，恢复原路径或将链接改到含 SKILL.md 的目录。",
        ];
  }
  if (entry?.status !== "invalid") return null;
  const [cause, fix] = {
    empty: [
      "空目录",
      "从原仓库或备份恢复完整内容到此目录，确认第一层有 SKILL.md。",
    ],
    contents: [
      "已有其他内容，缺少 SKILL.md",
      "先备份已有文件，再从原仓库的同一版本补回 SKILL.md。若只存放资料，无需新建空白文件。",
    ],
    nested: [
      "主文件在子目录中",
      "核对“" +
        entry.child +
        "”子目录。安装时选择包含 SKILL.md 的这一层，保留其他文件。",
    ],
    type: [
      "SKILL.md 不是普通文件",
      "先备份同名内容，再从备份恢复名为 SKILL.md 的 Markdown 文件。",
    ],
    unknown: [
      "未找到可用的 SKILL.md",
      "先核对目录与访问权限，再从原仓库或备份恢复包含 SKILL.md 的完整目录。",
    ],
  }[entry.missing] || ["缺少 SKILL.md", "检查目录层级，并从备份恢复主文件。"];
  return [
    cause,
    (shared > 1
      ? shared + " 个安装位置共用此目录，核对一次即可。"
      : entry.link
        ? "请核对软链接指向的目录。"
        : "") + fix,
  ];
}

function alertPath(path, source) {
  const txt = node("code", path, "realPath");
  const tools = box("inlineTools");
  const line = box("linkLine", txt, tools);
  const result = node("small", null, "openResult");
  result.setAttribute("role", "status");
  const option = state.alert_folders?.[path];
  if (
    !state.practice &&
    source?.available &&
    source.source_state !== "linked-file"
  ) {
    const action = openSourceAction(source);
    tools.append(action.open);
    line.append(action.result);
  } else if (!state.practice && option) {
    const label = {
      directory: "打开目录",
      target: "打开目标目录",
      parent: "打开所在目录",
    }[option.mode];
    const open = submit(
      label,
      () => api("open-alert-folder", { id: option.id }),
      () => {
        result.textContent = state.finder ? "已在访达中打开" : "已请求打开目录";
      },
      "sourceOpen",
      "folder",
    );
    open.title = (state.finder ? "在访达中打开 " : "打开 ") + option.folder;
    tools.append(open);
    line.append(result);
  } else if (!state.practice) {
    line.append(node("small", "无法确认可打开的目录，请核对路径或访问权限。"));
  }
  tools.append(copyPath(path, txt));
  return line;
}

function locationAdvice(x) {
  if (x.code === "folder") {
    return (
      {
        redirected: [
          "目录经过软链接",
          "工作台跳过了整层跳转的目录。若有意共享整个目录，可保留并在目标位置核对。需要逐个管理时，可在实际的 Agent 技能目录中按单个 Skill 建立软链接。",
        ],
        permission: [
          "读取权限不足",
          "先用当前用户确认能否打开目录和查看文件。需要授权时请联系目录所有者。",
        ],
        base: ["检查起点不可用", "确认项目根目录存在且包含正确的 Agent 目录。"],
        loop: [
          "目录链接循环",
          "核对链接是否指回自身或上级链接，并找回原目录。",
        ],
        not_directory: [
          "路径中存在非目录对象",
          "先核对文件类型，保留现有文件，确认 Agent 所需的文件夹位置。",
        ],
      }[x.reason] || [
        "目录读取失败",
        "核对文件夹是否可访问，磁盘是否在线，再重新检查。",
      ]
    );
  }
  if (x.code === "project") {
    return (
      {
        missing: [
          "找不到旧路径",
          "若项目在外接磁盘上，先连接磁盘。若已改名或搬迁，点“添加新项目目录”。",
        ],
        unreadable: [
          "项目不可读",
          "先核对目录与读取权限，无需重复添加同一目录。",
        ],
        not_directory: [
          "旧路径已不是目录",
          "核对实际项目文件夹，保留原路径上的文件。",
        ],
      }[x.reason] || [
        "不适合作为安装目标",
        "选择独立项目的根目录，避开主目录和 Agent 的技能目录。",
      ]
    );
  }
  return null;
}

function useRange(item) {
  if (!item.entries.length) return node("small", "已下载未安装");
  const ranges = node("details", null, "alertUsage");
  const agents = [...new Set(item.entries.map((e) => agent(e.agent)))];
  const names =
    agents.slice(0, 2).join("、") + (agents.length > 2 ? " 等" : "");
  ranges.append(
    node("summary", "查看安装范围 · " + item.entries.length + " 处 · " + names),
  );
  for (const entry of item.entries) {
    ranges.append(
      box(
        "rangeEntry",
        node(
          "span",
          agent(entry.agent) +
            " · " +
            (entry.project
              ? "项目安装 · " + shortName(entry.project)
              : "全局安装") +
            " · " +
            (entry.kind === "symlink" ? "软链接" : "实体目录"),
        ),
        node("code", entry.path, "realPath"),
      ),
    );
  }
  return ranges;
}

function compareInstalls(row, x, back) {
  const group = state.catalog.collisions.find((c) => c.name === x.name);
  const items = group.sources.map((path) =>
    state.catalog.items.find((s) => s.source === path),
  );
  row
    .querySelector(".alertName")
    .append(node("span", compareSources(items), "comparisonLabel"));
  for (const [i, path] of group.sources.entries()) {
    const item = items[i];
    const block = box("alertCompare");
    if (item) {
      const version = item.version?.value;
      const value = version ? "版本 " + version : "未声明版本";
      const versionLink = btn(
        "版本记录",
        () =>
          studySkill(item, null, {
            version: true,
            back,
            backLabel: "返回安装检查",
          }),
        "quiet",
      );
      block.append(
        box("alertName", node("strong", value), versionLink),
        useRange(item),
      );
    }
    block.append(alertPath(path, item));
    row.append(block);
  }
}

function alertEntry(x, entry, count, back) {
  const advice = alertAdvice(entry, count) || locationAdvice(x);
  const row = box(
    "alertRow",
    box(
      "alertName",
      node("strong", x.name),
      advice && node("span", advice[0], "alertCause"),
    ),
    x.code !== "project" && node("small", x.detail),
  );
  if (x.code === "collision") {
    compareInstalls(row, x, back);
  } else if (x.path) {
    row.append(alertPath(x.path));
  }
  if (entry?.link) {
    const label = entry.status === "invalid" ? "软链接指向" : "软链接原目标";
    row.append(
      box(
        "alertTarget",
        node("small", label),
        node("code", entry.target || entry.link, "realPath"),
      ),
    );
  }
  if (advice && !(state.practice && x.code === "project"))
    row.append(
      box("alertFix", node("strong", "建议"), node("span", advice[1])),
    );
  if (x.code === "project" && x.reason !== "unreadable" && !state.practice)
    row.append(
      box(
        "inlineTools",
        btn(
          "添加新项目目录",
          () => associate(null, "", false, back),
          "mini",
          "plus",
        ),
      ),
    );
  return row;
}

function alertRefresh(card, details, signal) {
  return submit(
    "重新检查",
    reload,
    () => {
      if (signal.aborted || !modal.open) return;
      const filter = details.querySelector('input[type="search"]')?.value || "";
      viewCoverage(card.key, filter);
      const panel = content.querySelector(".alertDetails");
      const result = node(
        "small",
        "已重新检查 · 上次 " + card.value,
        "alertUpdated",
      );
      result.setAttribute("role", "status");
      panel.querySelector(".alertTitle").after(result);
      panel.querySelector("button").focus({ preventScroll: true });
      panel.querySelector(".alertTitle").scrollIntoView({ block: "nearest" });
    },
    "mini",
    "refresh",
  );
}

function renderAlerts(parent, model, start, term, signal, securityKey) {
  const grid = box("alertGrid");
  const details = box("alertDetails");
  const cards = alertCards(model, state.practice, start, state.local_audit);
  const issues = new Map();
  const uses = new Map();
  for (const issue of state.catalog.issues) {
    issues.set(issue.path, issue);
    if (issue.status === "invalid")
      uses.set(issue.target, (uses.get(issue.target) || 0) + 1);
  }
  parent.append(grid, details);
  function choose(card) {
    [...grid.children].forEach((c, i) =>
      c.setAttribute("aria-pressed", String(cards[i] === card)),
    );
    const title = box(
      "alertTitle",
      node("h3", card.title + " · " + card.value),
    );
    details.replaceChildren(title);
    if (card.key !== "security")
      title.append(alertRefresh(card, details, signal));
    if (card.key === "security") {
      securityPanel(details, model.health, signal, securityKey, term);
      term = securityKey = "";
      return;
    }
    if (model.groups[card.key].length) details.append(checkGuide(card));
    if (card.key === "overlap") {
      if (!model.overlap.length) {
        details.append(
          node("p", "未发现全局和项目安装重叠，无需清理。", "helpLine"),
        );
        return;
      }
      const query = overlapListing(details, model.overlap);
      if (term) {
        query.value = term;
        query.oninput();
        term = "";
      }
      return;
    }
    const back = () =>
      viewCoverage(
        card.key,
        details.querySelector('input[type="search"]')?.value || "",
      );
    alertRows(
      details,
      model.groups[card.key],
      (x) => {
        const entry = issues.get(x.path);
        return alertEntry(
          x,
          entry?.status === x.code ? entry : null,
          uses.get(entry?.target),
          back,
        );
      },
      card.title,
      term,
    );
    term = "";
  }
  function paint(button, card) {
    button.className = "alertTile " + card.status;
    button.replaceChildren(
      node("span", card.title),
      node("strong", card.value),
      node("small", card.sub),
    );
  }
  for (const c of cards) {
    const b = btn("", () => choose(c));
    paint(b, c);
    grid.append(b);
    // A group can finish while a different category is open.
    if (c.key === "security")
      grid.addEventListener("checksupdated", () => {
        model = alertModel(state);
        Object.assign(
          c,
          alertCards(model, state.practice, undefined, state.local_audit).find(
            (item) => item.key === c.key,
          ),
        );
        paint(b, c);
        if (b.getAttribute("aria-pressed") === "true") {
          if (details.querySelector("progress"))
            details.querySelector("h3").textContent = c.title + " · " + c.value;
          else choose(c);
        }
      });
  }
  choose(
    cards.find((c) => c.key === start) ||
      cards.find((c) => c.status === "fault") ||
      cards.find((c) => c.status === "warn") ||
      cards.find((c) => c.status === "note") ||
      cards[0],
  );
}
function securityPanel(parent, h, signal, returnKey, filter = "") {
  const total = h.checked + h.unchecked.length + h.failed.length;
  const summary = box(
    "securityScope",
    node("strong", "已体检 " + h.checked + " / " + total + " 份可读原件"),
    node(
      "p",
      "风险和提醒均需人工判断。" +
        (h.partial ? h.partial + " 份有文件未覆盖。" : "") +
        "结果只代表当次扫描，本机服务重启后清空。修改脚本或资源后请重新体检。",
    ),
  );
  parent.append(summary);
  const pending = [...h.unchecked, ...h.failed];
  if (!state.local_audit) {
    parent.append(
      tip(
        "未接入本机 Skill Engineering。可选一份原件交给 Agent 体检。对话里的结果不会自动计入这里。",
      ),
    );
  } else if (total) {
    const controls = box("screenControls");
    parent.append(controls);
    if (groupInFlight) {
      controls.append(
        node("p", "正在完成上一组体检，结束后将更新结果。", "helpLine"),
      );
      return;
    }
    const chooseScope = () => {
      controls.replaceChildren();
      if (pending.length)
        controls.append(
          btn("体检未完成项", () => confirm(pending), "primary mini"),
        );
      if (h.checked)
        controls.append(
          btn(
            "重新体检全库",
            () => confirm(state.catalog.items.filter((s) => s.available)),
            "mini",
          ),
        );
    };
    const confirm = (items) => {
      controls.replaceChildren(
        node(
          "p",
          "将用 Skill Engineering 检查 " +
            items.length +
            " 份原件的文本副本，包括已下载未安装的 Skill。不会执行脚本或修改文件。关闭窗口或切换分类后，完成当前小组即停止。",
          "helpLine",
        ),
        btn(
          "开始体检 " + items.length + " 份",
          () => screen(items),
          "primary mini",
        ),
        btn("取消", chooseScope, "mini"),
      );
    };
    async function screen(items) {
      let stopped = false,
        done = 0;
      const stop = btn(
        "停止体检",
        () => {
          stopped = true;
          stop.disabled = true;
          stop.textContent = "正在停止…";
        },
        "mini",
      );
      const progress = node("p", "正在体检 0 / " + items.length, "helpLine");
      progress.setAttribute("role", "status");
      const meter = node("progress");
      meter.max = items.length;
      meter.value = 0;
      controls.replaceChildren(progress, meter, stop);
      tabs.hidden = list.hidden = summary.hidden = true;
      const active = () =>
        !signal.aborted && controls.isConnected && modal.open;
      try {
        while (done < items.length && active() && !stopped) {
          const group = items.slice(done, done + 4);
          let reply;
          groupInFlight = true;
          try {
            reply = await api("security-check", {
              items: group.map((s) => s.id),
            });
          } finally {
            groupInFlight = false;
            rememberChecks(reply?.security_checks);
          }
          done += group.length;
          if (!active()) return;
          meter.value = done;
          const latest = alertModel(state).health;
          progress.textContent =
            "已处理 " +
            done +
            " / " +
            items.length +
            " · 风险 " +
            latest.blocked.length +
            " · 需复查 " +
            latest.review.length +
            " · 失败 " +
            latest.failed.length;
        }
        if (active()) viewCoverage("security");
      } catch (e) {
        if (active()) {
          viewCoverage("security");
          error(new Error("本次体检中断。" + e.message));
        }
      }
    }
    chooseScope();
  }
  const labels = {
    blocked: "风险信号",
    review: "需复查",
    failed: "体检失败",
    unchecked: "未体检",
    clear: "未命中风险",
  };
  const tabs = box("scopeTabs securityTabs"),
    list = box("securityList");
  parent.append(tabs, list);
  function display(key, filter = "") {
    [...tabs.children].forEach((b, i) =>
      b.setAttribute("aria-pressed", String(Object.keys(labels)[i] === key)),
    );
    list.replaceChildren();
    if (!h[key].length) {
      list.append(node("p", "此分类暂无结果。", "helpLine"));
      return;
    }
    const partial = h[key].some((s) => state.security_checks?.[s.id]?.partial);
    const plan = securityAdvice(key, state.local_audit, partial);
    list.append(checkGuide(plan));
    alertRows(
      list,
      h[key],
      (s) => {
        const old = state.security_checks?.[s.id];
        const installed = s.entries.length > 0;
        const status = {
          blocked: installed ? "先暂停使用" : "先暂缓安装",
          review: "核对权限与用途",
          failed: "体检未完成",
          unchecked: "尚无当前体检结果",
          clear: old?.partial ? "部分文件未覆盖" : "已扫描内容未命中",
        }[key];
        const latest =
          key === "unchecked"
            ? ""
            : time(old.time) +
              (key === "failed"
                ? ""
                : " · 已扫描 " +
                  old.scanned +
                  " 份文件" +
                  (old.partial ? " · 部分未覆盖" : ""));
        const back = () => {
          const current = alertModel(state).health;
          const updated = securityOrder.find((k) =>
            current[k].some((item) => item.id === s.id),
          );
          viewCoverage(
            "security",
            list.querySelector("input")?.value || "",
            updated,
          );
        };
        const buttonName = {
          blocked: "复检并查看原因",
          review: "复检并查看提醒",
          failed: "重试体检",
          unchecked: "体检",
          clear: "重新体检",
        }[key];
        const action = state.local_audit
          ? btn(
              buttonName,
              () =>
                studySkill(s, null, {
                  audit: true,
                  back,
                  backLabel: "返回安装检查",
                }),
              "mini",
            )
          : healthButton({ item: s }, "请 Agent 体检");
        const extra =
          state.local_audit && key === "failed"
            ? btn(
                "请 Agent 体检",
                () => openHandoff(healthTarget({ item: s })),
                "quiet",
              )
            : key === "clear" && old?.partial
              ? btn(
                  "查看源文件",
                  () =>
                    studySkill(s, null, { back, backLabel: "返回安装检查" }),
                  "quiet",
                )
              : null;
        return box(
          "row",
          box(
            "info",
            node("h3", s.name),
            node("strong", status, "riskStep"),
            latest && node("p", latest),
            node("p", s.source, "path"),
            useRange(s),
          ),
          box("inlineTools", action, extra),
        );
      },
      labels[key],
      filter,
    );
  }
  for (const [key, label] of Object.entries(labels))
    tabs.append(btn(label + " " + h[key].length, () => display(key)));
  const selected =
    securityOrder.includes(returnKey) && h[returnKey].length
      ? returnKey
      : securityOrder.find((k) => h[k].length) || "unchecked";
  display(selected, filter);
}
