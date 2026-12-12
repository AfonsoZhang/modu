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

### Codex 远程插件

Codex 的用户插件可能登记在本机配置或远程插件安装目录。Modu 会核对远程安装标记、版本清单和适用的应用声明，排除已知预装项和仅有缓存的目录。安装记录不能证明账号仍已授权。使用旧版启动器时，请同时更新运行包中的页面和 Python 启动器。

例如，Codex 与 Antigravity 的 Gmail 都有安装记录时，Gmail 行会点亮两列。只要是不同市场里的同名自定义包，就不能单凭名称判断是同一个插件。点击状态可查看依据。WorkBuddy 的账号设置与全局开关冲突时，保留「已安装」并提示核对启用状态。

### 跨宿主查看安装状态

打开「全部扩展」后，每一行列出所有检测到的桌面宿主。卡片视图也保留所有宿主。点击宿主状态可查看检测依据和可用的官方入口。相同类型、来源可核实的同款服务会合并显示，原生插件和独立 MCP 保留为两类记录。

| 状态 | 含义 |
|---|---|
| 已安装 / 未安装 | 本机用户插件清单中有记录 / 没有记录。停用的插件仍计入已安装。 |
| 已配置 / 未配置 | 本机独立 MCP 配置中有记录 / 没有记录。未测试服务是否可连接。 |
| 待同步 | 本地工作区有修改，尚未写入目标宿主。 |
| 待核对 / 无法确认 | 插件由账号管理、当前宿主不提供可读清单，或本次读取不完整。 |

[Claude 插件保存在登录账号中](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)。Modu 只读取 Claude Desktop 本地 MCP。可在 [Claude Customize](https://claude.ai/customize) 核对账号插件。选择一个宿主和「未安装 / 未配置」可查看该宿主缺少的扩展。点击「全部扩展」清除宿主、类型、状态和搜索条件。查看状态不会自动安装或同步。

## GitHub 统一授权

打开 **添加扩展 → GitHub 官方扩展**，选择「使用本机 GitHub 登录」，或输入一次 GitHub PAT。Modu 向 GitHub 验证账号，并在官方托管 MCP 上完成握手、读取工具清单后保存授权。若现有登录缺少 MCP 权限，可换用有相应仓库权限的 PAT。

勾选桌面宿主（也可选择全部可用宿主），点击「将所选宿主加入同步」，再从同步计划写入。Codex Desktop、WorkBuddy、Antigravity App、Claude Desktop、ZCode 和 DeepSeek Harness 都可使用此入口。已检测到的 Cline Desktop 和 OpenCode Desktop 也适用。每个宿主以 stdio 调用 Modu 内置适配器，由适配器通过 HTTPS 直连 GitHub 官方服务。请将启动器保留在固定目录，宿主使用时管理页面可以关闭。

共享 PAT 保存在 Windows 凭据管理器或 macOS 钥匙串，依赖 Git for Windows 的 wincred 或 macOS Git 的 osxkeychain。复用 GitHub CLI 登录时，Modu 只保存 GitHub 用户名并按账号取用登录凭证。宿主配置和 Modu 备份只保存启动器命令。移除或更换授权后，现有连接的后续请求会停止，重启 MCP 服务即可采用新授权。已发出的请求可能继续完成。

旧版 Modu 生成的 GitHub 容器配置会标出「将旧容器配置改为直连」。勾选并同步后，原服务名及启停状态得到保留。手动配置的服务可在扩展库中单独管理。

「其他安装方式与宿主插件」保留宿主市场入口。宿主插件的 OAuth 由宿主管理。使用共享 PAT 时，Codex 的 API Key 登录模式与 WorkBuddy 对应的官方插件也可通过 Modu 启动，所选应用及其子进程可读取该 PAT。

[GitHub 官方 MCP](https://github.com/github/github-mcp-server#remote-github-mcp-server) · [Git 系统凭证组件](https://git-scm.com/doc/credential-helpers.html)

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
| DeepSeek Harness Desktop | 桌面 profile 注册且有安装清单的外部插件，以及通过官方 MCP Manager 注册的 Modu 服务 |
| Claude Desktop、Cline Desktop | 用户 MCP |
| ZCode | 已登记且本机有安装清单的用户插件及用户级 MCP 服务。原生配置为空时，读取桌面端实际使用的共享 MCP 清单。 |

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
