# Modu

Modu 在一个本地页面里管理独立桌面 Agent 的用户扩展。通过本机启动器打开后会自动检测桌面应用。在个人工作区查看各应用的宿主插件与独立配置的 MCP 服务，并按需一键同步兼容的 MCP 配置。

[English](README.en.md) · [贡献指南](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

## 运行

需要 **Python 3.11 或更高版本**。处理 DeepSeek 已有的 YAML 配置时还需要 PyYAML。Windows 可双击项目根目录或解压后的运行包中的 `Start-Modu.cmd`。各平台也可从同一目录运行以下命令。

```sh
python modu_sync.py
```

macOS 或 Linux 如使用 `python3`，将命令中的 `python` 换成 `python3`。启动器会打开本机浏览器。保持终端开启，按 Ctrl+C 可结束服务。首次从源码启动会自动生成前端页面。

## 自动检测本机环境

每次从本机启动器打开管理台，首页都会自动检测支持的独立桌面 Agent。侧栏、环境列表和扩展筛选只列出找到应用或专属配置的环境，并显示对应的产品图标。「查看环境」可展开检测依据。仅找到配置时标注「仅发现桌面配置」。安装新应用后可点击「重新检测」。

启动和「重新检测」都会只读加载用户扩展。检测结果会直接显示在扩展库中，保留尚未同步的编辑。写回配置或分发扩展需要点击同步。在「添加扩展」中可手动配置 MCP 服务，或从文件导入。手动添加时填写服务名、启动程序及参数（每行一个），或为支持的环境填写 Streamable HTTP 地址。保存到工作区后，点击「同步所有运行环境」写入所选环境。「GitHub 官方扩展」列出本机宿主可用的安装方式。从运行环境卡片打开时，会预选该环境。直接双击 HTML 可恢复或导出工作区备份。清单完整时显示扩展总数。部分环境读取成功时，「已列出扩展」显示当前清单中的数量。尚无可用结果时显示「—」。如果已发现桌面应用但清单仍待确认，请从新版运行包重新启动。默认端口被占用时，新启动器会使用另一个本机端口，浏览器工作区按端口分别保存。

扩展库显示用户安装的宿主插件和独立配置的 MCP 服务。插件包内的 Skill、命令和 Hook 随插件整体管理。宿主预置项及独立 Skill 不进入扩展库或同步计划。

## 在桌面宿主中接入 GitHub

打开 **添加扩展 → GitHub 官方扩展**。面板按本机检测结果列出入口。

| 桌面宿主 | 安装及授权 |
| --- | --- |
| Codex Desktop | 打开 OpenAI 精选市场的 GitHub 插件。ChatGPT 登录时在 Codex 中授权，API Key 登录可选共享 PAT。 |
| WorkBuddy | 打开 `codebuddy-plugins-official` 的 GitHub 插件，支持共享 PAT。旧版可在插件市场中搜索 GitHub。 |
| Antigravity App | 打开官方 Marketplace，搜索 GitHub 后点击 Add，按宿主提示授权。 |
| Claude Desktop、ZCode、DeepSeek Harness Desktop、Cline Desktop、OpenCode Desktop | 勾选目标后将 GitHub 官方 MCP 配置加入工作区，点击「同步所有运行环境」并核对写入计划。 |

本地 MCP 优先使用 PATH 中的官方 `github-mcp-server`（OAuth 需要 1.5.0 或更高版本）。也可使用 Docker 运行 GitHub 官方镜像 `ghcr.io/github/github-mcp-server`。请先启动 Docker 引擎，首次调用按提示完成设备码授权。凭证由各 MCP 服务进程在内存中持有，重启后可能需要再次授权。只读配置、宿主保留项和已有同名服务不会被这个安装入口覆盖。配置文件或清单仍由「重新检测安装记录」读取。

Codex 和 WorkBuddy 的 GitHub 插件在 PAT 模式下均连接 GitHub 官方托管的 MCP 服务。完全退出要使用 PAT 的桌面应用，在 Modu 中勾选目标、输入一次 GitHub PAT 并启动。Modu 将令牌放入所选子进程所需的环境变量，Codex 使用 `GITHUB_PAT_TOKEN`，WorkBuddy 使用 `GITHUB_PERSONAL_ACCESS_TOKEN`。宿主及其子进程可读取该凭证。手动输入的令牌仅用于本次启动。希望后续启动也能复用时，可通过凭证管理器为 Modu 启动器提供 `MODU_GITHUB_PAT`。此启动方式支持 Windows 和 macOS。

Codex 使用 ChatGPT 账号登录时，GitHub 插件采用 Codex 自己的账号授权。共享 PAT 适用于 Codex 的 API Key 登录模式和上述 WorkBuddy 插件。

[OpenAI 的 GitHub 插件](https://github.com/openai/plugins/tree/main/plugins/github) · [WorkBuddy 插件市场](https://www.workbuddy.cn/docs/workbuddy/Plugins) · [Antigravity 插件市场](https://antigravity.google/docs/remote-agents/#plugins) · [GitHub MCP 本地授权](https://github.com/github/github-mcp-server/blob/main/docs/oauth-login.md)

## 第一次同步

1. 点击 **同步所有运行环境**。个人工作区会显示发现的扩展、所属环境和启停状态。
2. 尝试在一个环境中停用某个 MCP 服务，重新同步。检查待写回文件和变更列表，然后点击 **应用全部变更**。
3. 要开启一键写回，勾选 **下次点击同步时，直接应用无冲突变更**。可单独开启兼容 MCP 服务的跨环境分发。

| 对象 | Modu 的处理方式 |
| --- | --- |
| MCP 服务 | 识别 JSON/JSONC 的 `mcpServers`、Codex TOML 的 `mcp_servers` 及 OpenCode 新旧 MCP 结构。可按环境编辑和启停。 |
| 共享 MCP | 向缺少该服务的环境复制兼容的标准输入输出命令及参数。含运行时专属字段、环境变量或同名定义冲突的服务会显示为跳过。 |
| 宿主插件 | 根据受支持的安装记录或插件清单展示。安装、升级与启停使用宿主自己的插件管理器。 |

同名冲突会逐项显示。若预览后文件被其他程序修改，Modu 会提示重新核对。现有 Agent 会话是否需要重新加载取决于其运行环境。

从文件导入 MCP 时，可勾选一个、多个或全部可用环境。选择一次 JSON 即可导入。需要稍后修改原文件时，勾选「保留原文件连接」，并在多选时指定写回使用的环境。导入后的写回需在该环境的「导出 MCP 清单」中预览并确认。工作区备份按原有环境恢复。

## 桌面应用

产品图标取自桌面应用的安装包、[Cline 的官方图标](https://github.com/cline/cline/blob/main/docs/assets/cline-icon-dark.svg)及 [OpenCode 品牌素材](https://opencode.ai/brand)。图标及商标归各自权利人所有。

| 应用 | 同步内容 |
| --- | --- |
| Codex Desktop、WorkBuddy | 用户 MCP 和已注册的用户插件。插件启停由宿主管理。 |
| OpenCode Desktop、Antigravity App | 用户 MCP 和受支持的插件清单 |
| DeepSeek Harness Desktop | 通过官方 MCP Manager 注册的 Modu 服务 |
| Claude Desktop、Cline Desktop | 用户 MCP |
| ZCode | 用户级 MCP 服务。原生配置为空时，读取桌面端实际使用的共享 MCP 清单。 |

同步范围限于独立桌面 Agent，排除所有 IDE，包括自带 Agent 的 Cursor、Kiro 和 Windsurf。

Modu 根据桌面应用的数据目录或桌面 profile 发现宿主。在 VS Code 中使用 Cline 需要安装并启用该扩展。Cline Desktop 有独立的桌面入口。仅安装命令行工具或 IDE 插件不会触发同步。Codex、OpenCode 等产品的桌面版和命令行版共用部分设置，修改这些设置会影响使用它们的两端。

Modu 根据系统目录、内置标记和 WorkBuddy 的预置插件索引识别预置项，在清单、分发源和写入目标中过滤这些扩展。用户自行安装的官方扩展仍可登记。宿主插件的安装和启用交给各宿主的插件管理器。

### DeepSeek Harness Desktop

桌面 profile 位于 `DSH_HOME/profiles/desktop`（默认 `~/.dsh/profiles/desktop`）。Modu 在 `cordis.patch.yml` 末尾维护独立区块，为同步的 MCP 服务添加官方 `@deepseek-ai/dsh-mcp-manager/server` 条目。重开桌面应用即可加载。读取已有 YAML 配置需要 PyYAML（`python -m pip install PyYAML`）。Modu 保留文件中原有的条目和注释，遇到同名服务或无法识别的结构会提示核对。

[官方 MCP Manager](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-manager)

### 与 CC Switch 的桌面端对比

以 Claude Desktop 为例，Modu 读写该应用自己的本地 MCP 配置。CC Switch 为 Claude Desktop 切换模型供应商，其手册说明该页面中的 MCP 和 Skills 面板作用于 Claude Code。[CC Switch 功能矩阵](https://github.com/farion1231/cc-switch#features)

### 自定义适配器

复制 `modu-runtimes.example.json` 为 `modu-runtimes.json`，声明 `platform` 为 `desktop`、`kind` 为 `standalone-agent`，填写唯一 ID、显示名称、实际根目录、配置文件路径及格式，重启启动器。格式可选 `json`、`toml` 或 `open`，分别使用上表的三类 MCP 配置结构。项目级配置可用单独的环境 ID 接入。每台设备的实际路径只写在本地配置中。

## 离线页面与数据

只需要维护清单时，可以直接打开构建产物 `Modu.html`。它支持工作区备份和恢复，以及浏览器已授权的文件操作。本机启动器提供自动发现和批量写回。

首次打开新版会将旧工作区中明确属于桌面应用的宿主插件和 MCP 关联迁移到新的浏览器存储键。共用 CLI 或插件来源的旧条目在发现桌面应用后重新读取。旧版浏览器存储仍保留原数据。

浏览器按来源保存工作区。从离线页面迁移到本机服务，先导出个人工作区备份，再在新页面导入。备份可能包含 MCP 参数、环境变量与凭据，请只使用合成配置提交示例、问题报告和测试。

## 构建与测试

```sh
python scripts/build.py
python -m unittest discover -s tests -p "test_*.py" -v
node tests/workspace.cjs
node tests/sync-ui.cjs
```

构建会生成 `dist/Modu.html` 和 `dist/Modu-Sync.zip`。前端测试需要 Node.js 22。Python 测试使用临时目录，前端测试使用内存中的工作区。CI 在 Windows、Ubuntu 和 macOS 上执行相同命令，覆盖 Python 3.11 和 3.13。开发与打包细节见[贡献指南](CONTRIBUTING.md)。
