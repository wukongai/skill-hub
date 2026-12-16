# Skill Hub

[English](README.en.md) · [课堂练习](docs/classroom.md) · [本机指南](docs/local.md) · [版本变化](CHANGELOG.md) · [MIT](LICENSE)

**Skill Hub 是本地 Skill 学习与管理工作台。** 从[概览](docs/distribution.md#从概览开始)查找公开 Skill 或选择本机原件，阅读文件和流程，借助 Skill Engineering 检查质量与风险，再决定是否安装到 Agent。当前为训练营学员版 `1.0.0`。本地运行，首次准备完成后，课堂练习无需账号、联网或真实用户数据。

在「我的技能」里，可以对每份原件[查看与学习、安装管理或健康体检](docs/distribution.md#单个-skill-的操作)。想知道最近用过哪些技能，打开[全库使用统计](docs/distribution.md#使用统计与个人笔记)，选择记录来源并点「读取所选记录」。列表会显示近 30 天使用次数和最近使用时间，支持按次数升序或降序排列。点「我的笔记」即可添加标签、评价和备注，点星标收藏。

## 下载与第一次启动

**[下载 Skill Hub 完整安装包 · Windows / Mac / Linux](https://github.com/wukongai/skill-hub/releases/download/v1.0.0/Skill-Hub-1.0.0.zip)**　[版本说明和校验文件](https://github.com/wukongai/skill-hub/releases/tag/v1.0.0)

1. 下载 **Skill-Hub-1.0.0.zip**，完整解压到一个准备长期保留的目录。GitHub 的 Source code 只含源码。无需 Git、账号、MCP 或手写 YAML。
2. Windows 双击 **SkillHub-Windows.bat**。Mac 双击 **打开我的技能库.command**。Linux 在解压目录运行 `bash 打开我的技能库.command`，用 Bash 执行同一份启动脚本。首次保持联网。缺少 uv 时，阅读来源提示，按回车同意或输入 n 取消。脚本会校验所需工具，按需下载 Python，准备个人专用环境。无需管理员权限。
3. 浏览器打开后看右上角的 **本机管理**。在概览找 Skill，或选择添加本地 Skill。课上练阅读可选择 `source/examples/meeting-notes`。只添加不会安装。想试装和撤销，Windows 双击 **Practice-Windows.bat**，Mac 双击 **打开练习.command**，Linux 运行 `bash 打开练习.command`，确认右上角为 **独立练习**。
4. 使用时保持终端窗口开启。按 Ctrl+C 停止，以后双击原来的文件即可。初次准备完成后，阅读、管理、练习可以离线使用。在线查找与下载仍需联网。完整本机体检需另接入 Skill Engineering。

**学员只需一份安装包。** `npx skills add wukongai/skill-hub` 给 Agent 添加使用指南和离线课堂。Windows 在当前用户可写的本地 NTFS 目录创建目录联接，Mac 和 Linux 创建软链接。两种方式都只维护一份原件，修改原件会同步反映到安装位置。撤销时只移除本次创建且指向未变的链接。

[启动排查与版本更新](docs/distribution.md#首次启动遇到问题)

## 看真源和软链接

在“我的技能”里，每一行对应一个真源目录。点“安装管理 → 查看路径”可打开原件，查看哪些 Agent 直接使用真源，哪些通过软链接使用。“安装管理 → 安装到其他位置”只创建软链接，修改原件后，各链接指向的内容随之更新。[查看示例](docs/distribution.md#真源和软链接)

## 怎样检查安装重叠

在“我的技能 → 已安装”点“安装管理 → 检查安装重叠”。如果只是想避免维护多份代码，同一真源的所有安装都可以保留。想精简安装时，只核对同一 Agent 在全局和项目中重复使用的项目软链接。多 Agent 共用真源无需处理。[判断是否保留](docs/distribution.md#安装重叠与清理建议)

## 套装怎么用

在“套装管理”点“创建套装”，起名并选择目标 Agent，再勾选 Skill。也可以从我的技能的单个 Skill 点“安装管理 → 加入套装”。保存清单不会安装。需要使用时再选择项目，预览路径并确认。[创建和使用套装](docs/distribution.md#创建和使用套装)

## 查找已安装的项目

点“我的技能 → 已安装 → 项目安装”，按项目名、路径或 Skill 搜索。工作台只读检查常用目录，按完整路径区分同名项目和 Codex 工作树。其他位置可以在“我的技能 → 已安装 → 项目安装”添加。

工作台支持 Codex、Claude Code、WorkBuddy、Antigravity、Kimi Code、Grok Build、Gemini CLI 的全局和项目路径，以及 Hermes Agent 全局路径。Grok Bot 和 Kimi Work 提供应用内管理指引。[项目与 Agent 说明](docs/distribution.md#本机-agent-与项目范围)

## 下载学习与安装使用

打开“找 Skill → 训练营开源”查看课程工具。内置目录支持离线筛选，点“刷新云端”查看最新发布。还可以选择[腾讯 SkillHub](https://skillhub.cn/)、[skills.sh](https://skills.sh/) 或 [GitHub](https://github.com/topics/agent-skills) 搜索。点“查看详情”，先核对来源和内容。

- **下载到技能库**　保存在本机，立刻阅读 SKILL.md。以后可在“我的技能”的“操作”列点[查看与学习](docs/distribution.md#查看与解读-skill)，对照主文件、流程图、脚本和资料学习，或在“源文件夹”里查原文。
- **下载并安装到 Agent 目录**　先保存本机副本，再选“项目安装”或“全局安装”。勾选 Agent，核对它的技能目录。确认后才创建软链接，取消会保留下载的文件。

[查看完整步骤](docs/distribution.md#找-skill-并安装)

## 用 Skill Engineering 学习和体检

在“我的技能”点“查看与学习”，先浏览“源文件夹”和 SKILL.md 原文。再点“Skill 详解”，对照真源看作者怎样组织流程、拆分文件。接入本机 [Skill Engineering](https://github.com/wukongai/skill-engineering) 后，点“健康体检”可查看问题、修改建议和验证方法。先在副本中练习。未配置工具、检查整个项目或安装前的公开版本时，可复制请求交给 Agent。[体检操作说明](docs/distribution.md#用-skill-engineering-体检)

## 打开我的技能库

“我的技能”分为“已安装”和“已下载未安装”。已安装的技能优先查看路径，需要在更多地方使用时点“安装管理 → 安装到其他位置”。下载和本地添加的未安装原件合并计数，均可阅读、体检或点“安装管理 → 安装到 Agent 目录”。也可以[按范围、来源、安装形式和版本号组合查找](docs/distribution.md#组合筛选)。我的技能 → 已安装下的“全局安装”和“项目安装”分别列出各自的安装，两个范围共有的 Skill 在总数里只计一次。点“安装管理 → 查看路径”核对原文件目录与软链接。点[安装检查](docs/distribution.md#安装检查与安全风险)查看断链、缺少主文件、重叠和同名来源。点简称可查看该类检查的完整名称和下一步，可直接打开目录、对照同名版本或核对安装范围。处理路径问题后点“重新检查”。安全风险需单独体检，未检查会明确标出。有运行记录时才显示相应标记，检查不会执行 Skill。

**[第 12 关 · 查看位置、核对版本、单项分发与撤销](docs/distribution.md)**

在 Mac 上完整解压，双击“打开我的技能库.command”。练习时使用“打开练习.command”。也可以在 wheel 所在目录执行下方命令打开个人技能库，`--from` 指定本地安装包，`--port 0` 自动选择端口。仅手动命令行方式需要自行准备 Python 3.10+ 和 uv。首次运行可能需要联网安装依赖。此命令不替换你原先的工具，关闭终端前用 Ctrl+C 停止服务。

```sh
uv tool run --from ./agent_skill_hub-1.0.0-py3-none-any.whl skillhub serve --port 0
```

如果要从源码长期安装，在源码根目录执行以下命令。第一行从本地源码安装 CLI，第二行打开独立练习环境。无需手写配置。也可以按上方教程安装 wheel。

```sh
uv tool install .
skillhub serve --practice
```

个人模式下点“安装管理 → 查看路径”核对原文件目录和每条软链接路径，点“打开目录”在文件管理器中定位原件，点“查看与学习 → 版本记录”核对变化。也可点版本号直接查看。已有文件可点“添加本地 Skill”登记原目录。要安装时，在未安装的一行点“安装管理 → 安装到 Agent 目录”，选择范围和 Agent，预览后再确认。点技能库中的项目名可查看该工作文件夹里安装的 Skill。你也可以在“我的技能 → 已安装 → 项目安装”中点“添加项目目录”，保存后选择“安装单个 Skill”。添加目录本身不会安装任何 Skill。练习模式只操作示例，切回个人模式可在目标项目中运行 `skillhub serve --project .`。

## 可选的离线盘点课堂

[离线课堂 HTML（请下载保存）](skills/skill-hub/assets/skill-hub-classroom.html) → 用浏览器打开 → 点击「查看练习」。先搜索 **Writing Helper**，比较两个入口；再检查 **Research Notes** 的断链。打开「脱敏导出」，下载带 `demo` 标记的 JSON。离线页面不能检测本机。

如果已经下载本仓库，也可以双击 `skills/skill-hub/assets/skill-hub-classroom.html`。

## 安装

需要完整网页请按[下载与第一次启动](#下载与第一次启动)操作。以下是可选的 Agent 指南和只读工具。

### 在 Agent 中使用

在独立练习目录运行下列命令，通过标准安装器选择项目范围和所用宿主。此命令取公开仓库默认分支，如需与下载包一致的指引，可打开包内的 `source/skills/skill-hub/SKILL.md`。

```sh
npx skills add wukongai/skill-hub
```

安装后对 Agent 说「用 Skill Hub 带我做第一次资产盘点练习，先用演示数据」。Skill 随附离线课堂。需要真实盘点时再安装下面的本机工具。

### 可选的独立只读检查

需要 Python 3.10 以上和 uv。在解压的源码根目录运行。下列第一条命令将本版本的 CLI 安装到独立环境，第二条命令只提供检查和报告功能，可以选择当前目录。日常使用上面的技能库即可。首次使用无需创建注册表。

```sh
uv tool install .
skillhub open --project .
```

选择实际要读取的 Agent 和范围。推荐先用练习目录，默认端口为 4174。按 Ctrl+C 结束。其他安装方式、配置优先级与卸载见[本机指南](docs/local.md)。

## 读懂结果

| 问题 | 如何判断 |
| --- | --- |
| 有多少独立资产 | 有效登记来源和手工安装按解析后的目录去重 |
| 这份 Skill 安装在哪里 | 对照全局安装和项目安装，按完整项目路径和 Agent 核对 |
| 看到目录就能用吗 | 只能确认文件证据，宿主识别和执行需要分别验证 |
| 需要修复什么 | 先核对断链、同名异源、分配偏差和缺失范围。盘点不会自动清理 |
| 插件怎么计数 | 可选观察 Claude Code 全局缓存和启用配置，组件单列 |

[Skill Engineering](https://github.com/wukongai/skill-engineering) 负责创建、检查与维护单个 Skill。Skill Hub 负责资产盘点、安装关系和项目分配。两者可独立使用。

## 公开预览范围

课堂建议使用近期桌面浏览器。Windows 请使用可写的本地 NTFS 目录。真实安装依赖本地文件和权限，未提供在线多租户服务。原始 JSON 和浏览器本地历史可能含个人路径，请只分享核对过的脱敏预览。

开发者可参阅[贡献与测试](CONTRIBUTING.md)。反馈请写明版本、系统、宿主和可复现步骤，附虚构样例，不提交私有目录或原始配置。
