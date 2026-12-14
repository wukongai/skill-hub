# Skill Hub

[English](README.en.md) · [课堂练习](docs/classroom.md) · [本机指南](docs/local.md) · [版本变化](CHANGELOG.md) · [MIT](LICENSE)

**看清你装了哪些 Skill，每个 Agent 在哪里找到它们，以及哪些入口需要核对。** 当前为训练营公开预览版 `1.0.0rc2`。本地运行，课堂练习无需账号、联网或真实用户数据。

## 第一次体验

[直接下载离线课堂 HTML](https://github.com/wukongai/skill-hub/releases/download/v1.0.0rc2/skill-hub-classroom.html) → 用浏览器打开 → 点击「查看练习」。先搜索 **Writing Helper**，比较两个入口；再检查 **Research Notes** 的断链。打开「脱敏导出」，下载带 `demo` 标记的 JSON。离线页面不能检测本机。

如果已经下载本仓库，也可以双击 `skills/skill-hub/assets/skill-hub-classroom.html`。

## 安装

### 在 Agent 中使用

在独立练习目录运行下列命令，通过标准安装器选择项目范围和所用宿主。

```sh
npx skills add wukongai/skill-hub
```

安装后对 Agent 说「用 Skill Hub 带我做第一次资产盘点练习，先用演示数据」。Skill 随附离线课堂。需要真实盘点时再安装下面的本机工具。

### 在自己电脑上盘点

需要 Python 3.10 以上和 uv。下列第一条命令将本版本的 CLI 安装到独立环境，第二条命令启动只读工作台并将当前目录列为可选项目。首次使用无需创建注册表。

```sh
uv tool install https://github.com/wukongai/skill-hub/releases/download/v1.0.0rc2/agent_skill_hub-1.0.0rc2-py3-none-any.whl
skillhub open --project .
```

选择实际要读取的 Agent 和范围。推荐先用练习目录，默认端口为 4174。按 Ctrl+C 结束。其他安装方式、配置优先级与卸载见[本机指南](docs/local.md)。

## 读懂结果

| 问题 | 如何判断 |
| --- | --- |
| 有多少独立资产 | 有效登记来源和手工安装按解析后的目录去重 |
| 哪些入口属于同一份 Skill | 查看全局与项目路径、Agent 和来源，不靠名称猜测 |
| 看到目录就能用吗 | 只能确认文件证据，宿主识别和执行需要分别验证 |
| 需要修复什么 | 先核对断链、同名异源、分配偏差和缺失范围。盘点不会自动清理 |
| 插件怎么计数 | 可选观察 Claude Code 全局缓存和启用配置，组件单列 |

[Skill Engineering](https://github.com/wukongai/skill-engineering) 负责创建、检查与维护单个 Skill。Skill Hub 负责资产盘点、安装关系和项目分配。两者可独立使用。

## 公开预览范围

课堂建议使用近期桌面浏览器。本机 CLI 优先面向 macOS 与 Linux，Windows 原生链接管理尚未验证。真实安装依赖本地文件和权限，未提供在线多租户服务。原始 JSON 和浏览器本地历史可能含个人路径，请只分享核对过的脱敏预览。

开发者可参阅[贡献与测试](CONTRIBUTING.md)。反馈请写明版本、系统、宿主和可复现步骤，附虚构样例，不提交私有目录或原始配置。
