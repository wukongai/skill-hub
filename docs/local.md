# 本机盘点和项目分配

[返回首页](../README.md) · [回到离线练习](classroom.md)

**第一次分发**　推荐从[第 12 关图形化练习](distribution.md)开始。以下章节供需要命令行的用户参考。

## 从空环境开始

想直接使用工作台，请[下载完整安装包](distribution.md#下载与第一次启动)。启动文件会准备依赖和空配置。以下是开发者和手动管理用户的可选流程。

在已激活的独立 Python 3.10+ 环境中，进入解压的源码目录执行 `python -m pip install .`，或使用首页的 uv 安装命令。运行 `skillhub open --project .`，选择要扫描的范围。要在终端查看演示数据可用 `skillhub inspect --demo --json`。去掉 `--demo` 会读取本机，输出含原始路径。

默认适配 Codex 的 `.agents/skills` 和 Claude Code 的 `.claude/skills`。没有读取权限、根目录缺失或宿主使用其他目录时，查看覆盖说明。按需用 `--port 0` 让系统选择端口，`--no-browser` 仅启动服务。历史保存到当前浏览器的同一源，切换端口后不能共用。

## 个人配置

无需初始化即可用空登记表盘点。希望管理分配时执行 `skillhub init`，在 `~/.skillhub` 中建立空注册表、适配器和 Profile 目录，已有文件保持不变。优先级为全局参数 `--root`、环境变量 `SKILLHUB_HOME`、用户配置目录。可用 `skillhub --root ./practice-hub init` 创建独立练习环境，后续每条命令都指定同一根目录。

在个人配置目录中编辑 `registry.yaml`，将样例路径换成自己维护的绝对目录。该目录必须有 SKILL.md。勿登记插件缓存。

```yaml
skills:
  notes:
    display_name: notes
    source: /example/notes
```

在 `profiles/writing.yaml` 中列出要分配的组合。

```yaml
name: writing
adapters: [codex, claude-code]
enable: [notes]
```

`skillhub list` 查看登记来源，`skillhub list --profiles` 查看组合。用 `skillhub sync-plan --profile writing --project ./practice-project --json` 对已存在的练习项目生成计划。只保存计划，检查冲突和目标后再决定是否安装。

## 管理操作和退出

以下命令会产生写入，只在备份并确认目标后使用。不要用主目录做首次练习。

- `skillhub install --plan PLAN_ID --apply` 只补齐计划中的缺项。真实来源更新会通过链接体现。
- `skillhub verify --record RECORD_ID` 核对实际入口并记录验证结果。
- `skillhub undo --record RECORD_ID --apply` 只撤销本次创建且仍匹配的入口，发现漂移时停止。新 Profile 记录同步恢复原分配。
- `skillhub serve` 打开本机管理台。初次使用建议加上 `--practice` 独立练习。日常查看安装和报告请用技能库里的“安装检查”。只想检查指定范围且无需任何安装功能时用 `skillhub open --project .`。
- 使用 uv 安装的 CLI，可用 `uv tool uninstall agent-skill-hub` 卸载。使用独立虚拟环境安装的 CLI，可在该环境运行 `python -m pip uninstall agent-skill-hub`。卸载不清理私人配置和已创建链接。Agent 指引通过安装时使用的 skills 工具管理。
