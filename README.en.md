# Modu

Modu is a local extension manager for Claude Code, Codex CLI, Gemini CLI and OpenCode. Inspect the installed extensions in one workspace, change their state per runtime, and optionally distribute compatible MCP servers or complete Skill packages. The current interface is in Simplified Chinese.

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

## Build and test

```sh
python scripts/build.py
python -m unittest discover -s tests -p "test_*.py" -v
node tests/workspace.cjs
node tests/sync-ui.cjs
```

The build produces a self-contained `dist/Modu.html` and a ready-to-run `dist/Modu-Sync.zip`. Node.js 22 runs the frontend checks. The offline page and the local service have separate browser storage. Use a workspace export and import to migrate between them. Workspace backups can contain credentials from MCP configuration.
