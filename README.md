# Modu

在一个本地页面里管理 Claude Code、Codex CLI、Gemini CLI 和 OpenCode 的扩展。Modu 读取各运行环境的用户级配置，按环境记录启停状态，也可以把兼容的 MCP 服务和完整 Skill 包补齐到其他环境。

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
