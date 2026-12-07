# Modu

Modu manages extensions across 19 agent runtimes. Inspect user-level configuration in one workspace and distribute compatible MCP servers and complete Skill packages. Runtime cards link to publisher documentation or the official extension. The interface is in Simplified Chinese.

[中文说明](README.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

## Run

From a source checkout or an extracted runtime package, use Python 3.11 or later.

```sh
python modu_sync.py
```

On Windows you can also double-click `Start-Modu.cmd`. Keep the terminal open while using the application. The launcher opens a local browser tab. A source checkout builds its frontend at startup. Python's standard library provides all runtime dependencies.

## Sync

Select **同步所有运行环境** to discover the configured runtimes and import their user-level inventories into your personal workspace. Each extension can have a different state in each runtime. Preview the proposed changes before applying them. Enable the one-click option to apply conflict-free changes on the next sync.

MCP distribution supports compatible stdio commands and arguments. Skill distribution copies the definition, scripts and resources into missing destinations. The sync report identifies incompatible definitions and conflicts. Plugin and Hook manifests are inventory-only.

To register another compatible runtime, copy `modu-runtimes.example.json` to `modu-runtimes.json`, edit the local paths and restart the launcher. The supported configuration shapes are `mcpServers` JSON/JSONC, `mcp_servers` TOML and OpenCode MCP JSON/JSONC.

| Sync scope | Built-in runtimes |
| --- | --- |
| MCP and Skills | Claude Code, Codex CLI, Gemini CLI, OpenCode, WorkBuddy, Antigravity App / CLI, Cursor, GitHub Copilot CLI, Kimi CLI, Kimi Code CLI, Qwen Code, Kiro, Windsurf |
| Skills and MCP through an official plugin overlay | DeepSeek Harness |
| MCP configuration | VS Code (existing default user MCP profile), Cline (native or official VS Code extension configuration) |
| Skills | OpenClaw, Hermes Agent, ZCode |

Modu hides host-provided items from inventory and distribution when their origin is identifiable from reserved directories, WorkBuddy's builtin source records or matching Hermes bundled-package hashes. User-installed official extensions remain manageable. New workspaces open the personal inventory.

Sync checks both endpoints. A preset stays excluded across shared directories, and an MCP entry that invokes a bundled component stays local. A package that embeds a known preset is skipped as a whole. Distribution respects reserved names at the destination and rechecks ownership when applying a preview.

DeepSeek Harness discovers personal Skills in `DSH_HOME/skills` and shared Skills in `DSH_AGENTS_HOME/skills`. These default to `~/.dsh/skills` and `~/.agents/skills`. Modu can distribute directory packages and manage flat Markdown Skills locally. MCP distribution produces a separate `modu-mcp.patch.yml` under the Harness home with one official `@deepseek-ai/dsh-mcp-manager/server` row per service. Load it using a profile that mounts MCP Manager, for example `dsh --profile web --patch "<absolute patch path>"`. The sync panel displays the actual path. Other profiles and live registrations are managed in Harness. [Official MCP Manager](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-manager)

## Build and test

```sh
python scripts/build.py
python -m unittest discover -s tests -p "test_*.py" -v
node tests/workspace.cjs
node tests/sync-ui.cjs
```

The build produces a self-contained `dist/Modu.html` and a ready-to-run `dist/Modu-Sync.zip`. Node.js 22 runs the frontend checks. The offline page and the local service have separate browser storage. Use a workspace export and import to migrate between them. Workspace backups can contain credentials from MCP configuration.
