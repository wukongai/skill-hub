"use strict";
const storeKey = "skillhub.inspector.history.v1";
function historyData(key = storeKey) {
  const saved = JSON.parse(localStorage.getItem(key) || "[]");
  if (!Array.isArray(saved)) throw new Error();
  return saved;
}
function saveReport(report, key = storeKey) {
  const items = historyData(key);
  if (!items.some((x) => x.id === report.id))
    localStorage.setItem(key, JSON.stringify([report, ...items]));
}
// Use a whitelist. Never interpolate raw paths, project names, or diagnostic messages.
function redacted(r) {
  const aliases = new Map();
  function alias(kind, value) {
    if (value == null) return null;
    if (!aliases.has(kind)) aliases.set(kind, new Map());
    const map = aliases.get(kind);
    if (!map.has(value)) map.set(value, kind + "-" + (map.size + 1));
    return map.get(value);
  }
  return {
    schema: 1,
    id: r.id,
    time: r.time,
    mode: r.mode,
    status: r.status,
    scenario: r.scenario,
    ranges: r.ranges.map((x) => ({
      scope: x.scope,
      agent: alias("agent", x.agent),
      root: alias("path", x.path),
      count: x.count,
      failed: !!x.error,
    })),
    assets: r.assets.map((x) => ({
      name: alias("name", x.name),
      source: alias("source", x.source),
      registered: !!x.keys.length,
    })),
    entries: r.entries.map((x) => ({
      name: alias("name", x.name),
      scope: x.scope,
      agent: alias("agent", x.agent),
      path: alias("path", x.path),
      source: alias("source", x.source),
      kind: x.kind,
      evidence: x.evidence?.label || "未验证",
      profiles: x.profiles.map((p) => alias("profile", p)),
    })),
    issues: r.issues.map((x) => ({
      kind: x.kind,
      name: alias("name", x.name),
      path: alias("path", x.path),
      source: alias("source", x.source),
    })),
    plugins: r.plugins.map((x) => ({
      plugin: alias("plugin", x.plugin),
      component: alias("name", x.name),
      path: alias("path", x.path),
      version: alias("version", x.version),
      enabled: x.enabled,
    })),
    counts: Object.fromEntries(
      ["assets", "entries", "issues", "plugins"].map((k) => [k, r[k].length]),
    ),
    limitations: [
      "按真实目录去重，插件另计。",
      "记录来自文件、配置和已有观察。本次检查不执行 Skill。",
      r.status === "partial"
        ? "部分读取失败，结果不完整。"
        : "已读取所选目录。",
      r.plugins.length
        ? "仅展示已观察的插件组件。"
        : "无插件观察，不能判断是否安装。",
    ],
  };
}
