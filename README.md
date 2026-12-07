# Modu

在一个本地页面里管理 19 个 Agent 运行环境的扩展。Modu 读取本机的用户级配置，把兼容的 MCP 服务和完整 Skill 包补齐到已识别的环境。在「运行环境」页可查看每个适配器支持的功能与厂商文档。

[English](README.en.md) · [贡献指南](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

## 运行

需要 **Python 3.11 或更高版本**，运行时仅依赖标准库。Windows 可双击项目根目录或解压后的运行包中的 `Start-Modu.cmd`。各平台也可从同一目录运行以下命令。

```sh
python modu_sync.py
```

macOS 或 Linux 如使用 `python3`，将命令中的 `python` 换成 `python3`。启动器会打开本机浏览器。保持终端开启，按 Ctrl+C 可结束服务。首次从源码启动会自动生成前端页面。

## 第一次同步

1. 点击 **同步所有运行环境**。个人工作区会显示发现的扩展、所属环境和启停状态。示例工作区独立保存。
2. 尝试在一个环境中停用某项扩展，重新同步。检查待写回文件和变更列表，然后点击 **应用全部变更**。
3. 要开启一键写回，勾选 **下次点击同步时，直接应用无冲突变更**。跨环境分发 MCP 和 Skill 都可以单独开启。

| 对象 | Modu 的处理方式 |
| --- | --- |
| MCP 服务 | 识别 JSON/JSONC 的 `mcpServers`、Codex TOML 的 `mcp_servers` 及 OpenCode 新旧 MCP 结构。可按环境编辑和启停。 |
| 共享 MCP | 向缺少该服务的环境复制兼容的标准输入输出命令及参数。含运行时专属字段、环境变量或同名定义冲突的服务会显示为跳过。 |
| Skill | 扫描 `SKILL.md`，可分发含脚本和资源的完整目录。已存在的目标与内容不同的同名包会保留原样。 |
| Command、Agent、Rule | 识别支持目录内的 Markdown 定义文件，通过可逆的文件名变更控制启停。 |
| Plugin、Hook | 将受支持的清单文件纳入库存，安装与启停沿用各运行环境自身的机制。 |

同名冲突会逐项显示。若预览后文件被其他程序修改，Modu 会提示重新核对。现有 Agent 会话是否需要重新加载取决于其运行环境。

## 添加运行环境

| 本机同步范围 | 内置环境 |
| --- | --- |
| MCP 与 Skill | Claude Code、Codex CLI、Gemini CLI、OpenCode、WorkBuddy、Antigravity App / CLI、Cursor、GitHub Copilot CLI、Kimi CLI、Kimi Code CLI、Qwen Code、Kiro、Windsurf |
| MCP 与 Skill，MCP 通过官方插件补丁加载 | DeepSeek Harness |
| MCP 配置 | VS Code（已有默认用户 MCP 配置）、Cline（原生配置或官方 VS Code 插件配置） |
| Skill | OpenClaw、Hermes Agent、ZCode |

插件安装和升级沿用厂商工具。Modu 可读取 Antigravity 的插件清单，以及 Gemini CLI 和 Qwen Code 的扩展清单。受限工具列表、凭据和环境专属字段会保留在来源环境。

个人清单会过滤能确认来源的宿主预置项，包括系统 Skill 目录、宿主内置插件缓存、WorkBuddy 标记为 `builtin` 的文件和与 Hermes 分发清单哈希相符的 Skill。过滤在生成清单与分发计划时生效。手动安装的官方扩展仍可管理，新工作区默认打开个人清单。

同步会核对来源和目标。共享目录中的预置 Skill、指向宿主内置组件的 MCP 和夹带预置扩展的 Skill 包会跳过。目标已有同名预置项时也会跳过写入。应用预览时再次检查来源，以宿主当前的记录为准。

### DeepSeek Harness

Modu 发现 `DSH_HOME`（默认 `~/.dsh`）后同步其个人 Skill，也读取 `DSH_AGENTS_HOME/skills`（默认 `~/.agents/skills`）。目录型 Skill 可以跨环境分发，单文件 Skill 可在原环境登记和启停。

勾选「分发兼容 MCP」会为需要同步的服务生成 `DSH_HOME/modu-mcp.patch.yml`。每个服务使用官方 `@deepseek-ai/dsh-mcp-manager/server` 插件。用已装载 MCP Manager 的 profile 启动，示例为 `dsh --profile web --patch "<补丁绝对路径>"`。同步窗口会显示实际路径。Modu 维护此补丁中的服务，其他 profile 和实时注册的服务由 Harness 管理。[官方 MCP Manager](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-manager) · [官方 Skill 目录规范](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.md)

### 自定义适配器

复制 `modu-runtimes.example.json` 为 `modu-runtimes.json`，填写唯一 ID、显示名称、实际根目录、配置文件路径及格式，重启启动器。格式可选 `json`、`toml` 或 `open`，分别使用上表的三类 MCP 配置结构。项目级配置可用单独的环境 ID 接入。每台设备的实际路径只写在本地配置中。

## 离线页面与数据

只需要维护清单时，可以直接打开构建产物 `Modu.html`。它支持工作区备份和恢复，以及浏览器已授权的文件操作。本机启动器提供自动发现和批量写回。

浏览器按来源保存工作区。从离线页面迁移到本机服务，先导出个人工作区备份，再在新页面导入。备份可能包含 MCP 参数、环境变量与凭据，请只使用合成配置提交示例、问题报告和测试。

## 构建与测试

```sh
python scripts/build.py
python -m unittest discover -s tests -p "test_*.py" -v
node tests/workspace.cjs
node tests/sync-ui.cjs
```

构建会生成 `dist/Modu.html` 和 `dist/Modu-Sync.zip`。前端测试需要 Node.js 22。Python 测试使用临时目录，前端测试使用内存中的工作区。CI 在 Windows 和 Linux 上执行相同命令。开发与打包细节见[贡献指南](CONTRIBUTING.md)。
