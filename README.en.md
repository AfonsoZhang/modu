# Modu

Modu manages extensions for standalone desktop agents. Inspect host plugins and independently configured MCP servers in one workspace and sync compatible MCP configurations. Runtime cards link to publisher documentation or the official extension. The interface is in Simplified Chinese.

[中文说明](README.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

## Run

From a source checkout or an extracted runtime package, use Python 3.11 or later.

```sh
python modu_sync.py
```

On Windows you can also double-click `Start-Modu.cmd`. Keep the terminal open while using the application. The launcher opens a local browser tab. A source checkout builds its frontend at startup. Opening an existing DeepSeek desktop YAML configuration also requires PyYAML.

## Automatic desktop detection

Opening Modu through the local launcher starts a read-only scan. Open the environment view to see matched app locations, desktop registrations and profile paths. A profile on its own is labeled separately because it may outlive an installation. The sidebar, environment cards, and extension selectors show only detected apps or desktop profiles, with their product icons. Refresh after installing another app. Select **添加扩展** to configure an MCP service or import from a file. Enter its name and executable with one argument per line, or supply a Streamable HTTP URL for a supported host. Save the configuration, then sync to write it to the selected runtimes. Use the official host plugins tab for supported installs, then refresh the installation status. Opening it from a runtime card preselects that runtime. The standalone HTML can restore or export a workspace backup. Open it through the launcher to see detected hosts and their extensions. The dashboard shows the full total after a complete scan. Partial scans show the number of listed extensions, and a dash indicates that no count is available. If an older launcher discovers apps but cannot return the full catalog, start the updated package. When the default port is in use, the launcher opens a different local port. Browser workspaces are stored separately per port.

The catalog includes user-installed host plugins and individually configured MCP services. Skills, hooks and commands packaged inside a plugin follow that plugin. Preinstalled entries and standalone Skills are excluded from discovery and sync.

A JSON import can target one, several, or all available runtimes. To keep the file available for writeback in a supported browser, enable the file connection and select which runtime supplies its configuration. Preview and confirm writeback in that runtime’s MCP export dialog. Workspace backups restore their original bindings.

## Connect desktop hosts to GitHub

Open **添加扩展 → GitHub 官方扩展**. Modu lists installation options for detected desktop hosts.

| Desktop host | Installation and authorization |
| --- | --- |
| Codex Desktop | Open the GitHub plugin in the OpenAI curated marketplace. ChatGPT sessions authorize inside Codex. API-key sessions can use the shared PAT. |
| WorkBuddy | Open GitHub from `codebuddy-plugins-official`. This plugin supports the shared PAT. Older versions can search the marketplace for GitHub. |
| Antigravity App | Open the official Marketplace, search for GitHub and select Add. Authorize inside the host. |
| Claude Desktop, ZCode, DeepSeek Harness Desktop, Cline Desktop, OpenCode Desktop | Select hosts, add GitHub's official MCP configuration to the workspace, then sync and review the changes. |

Local MCP connections prefer the official `github-mcp-server` binary on PATH (OAuth requires v1.5.0 or later). If Docker is available, Modu can instead configure GitHub's `ghcr.io/github/github-mcp-server` image. Start the Docker engine before use and follow the device-code prompt. Each server process keeps its own OAuth token in memory and may prompt again after restarting. Existing services, reserved names and read-only hosts are protected.

To use one GitHub personal access token, fully quit the selected apps, select them in Modu, enter the PAT once, and launch them. The launcher passes the credential to Codex as `GITHUB_PAT_TOKEN` and WorkBuddy as `GITHUB_PERSONAL_ACCESS_TOKEN`. Each selected host and its child processes can read it. Hand-entered tokens are only used for that launch. A secret manager can supply `MODU_GITHUB_PAT` to the launcher for reuse. Launching with a PAT supports Windows and macOS. Codex uses this mode for API-key sessions. ChatGPT-login sessions authorize the GitHub connector inside Codex.

[OpenAI GitHub plugin](https://github.com/openai/plugins/tree/main/plugins/github) · [WorkBuddy marketplace](https://www.workbuddy.cn/docs/workbuddy/Plugins) · [Antigravity plugins](https://antigravity.google/docs/remote-agents/#plugins) · [GitHub MCP local authorization](https://github.com/github/github-mcp-server/blob/main/docs/oauth-login.md)

## Sync

Startup and refresh load user extensions into the catalog in memory, preserving pending edits. Select **同步所有运行环境** to reconcile or distribute changes. Each extension can have a different state in each runtime. Preview the proposed changes before applying them. Enable the one-click option to apply conflict-free changes on the next sync.

MCP distribution supports compatible stdio commands and arguments. The sync report identifies incompatible definitions and conflicts. The GitHub installation flow uses each supported host’s official marketplace.

To register another compatible runtime, copy `modu-runtimes.example.json` to `modu-runtimes.json`, edit the local paths and restart the launcher. The supported configuration shapes are `mcpServers` JSON/JSONC, `mcp_servers` TOML and OpenCode MCP JSON/JSONC.

| Desktop application | Managed user extensions |
| --- | --- |
| Codex Desktop, WorkBuddy | MCP and registered user plugins. Plugin state is managed in the host app. |
| OpenCode Desktop, Antigravity App | MCP and supported plugin manifests |
| DeepSeek Harness Desktop | MCP services registered through the official MCP Manager |
| Claude Desktop, Cline Desktop | MCP |
| ZCode | User MCP servers. An active shared fallback is inventoried read-only. |

The catalog covers standalone desktop agents. All IDEs, including Cursor, Kiro and Windsurf, are excluded. Desktop profiles or application data establish discovery. Installing an IDE extension or CLI alone cannot activate an adapter. Some desktop apps share user settings with their CLI. Custom adapters require the `platform` field set to `desktop` and `kind` set to `standalone-agent`. When upgrading, Modu migrates unambiguous plugin and MCP desktop bindings and rediscovers shared desktop/CLI bindings. The previous browser workspace is retained under its original storage key.

Modu excludes host-provided entries from inventory, sources and destinations using reserved directories and provenance metadata. User-installed official extensions remain manageable. The host's plugin manager handles plugin installation and activation.

DeepSeek uses `DSH_HOME/profiles/desktop/cordis.patch.yml`. Modu appends its own block of official `@deepseek-ai/dsh-mcp-manager/server` entries and preserves existing settings and comments. Restart the desktop app to load changes. Install PyYAML with `python -m pip install PyYAML` to read an existing YAML sequence. Unsupported layouts and name conflicts are skipped. [Official MCP Manager](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/mcp/mcp-manager)

For Claude Desktop, Modu manages the app's user MCP configuration. CC Switch manages providers for Claude Desktop and documents that the MCP and Skills panels on that page target Claude Code. [CC Switch feature matrix](https://github.com/farion1231/cc-switch#features)

## Build and test

```sh
python scripts/build.py
python -m unittest discover -s tests -p "test_*.py" -v
node tests/workspace.cjs
node tests/sync-ui.cjs
```

The build produces a self-contained `dist/Modu.html` and a ready-to-run `dist/Modu-Sync.zip`. Node.js 22 runs the frontend checks. The offline page and the local service have separate browser storage. Use a workspace export and import to migrate between them. Workspace backups can contain credentials from MCP configuration.

Product icons come from the desktop app packages, [Cline’s official icon](https://github.com/cline/cline/blob/main/docs/assets/cline-icon-dark.svg), and the [OpenCode brand kit](https://opencode.ai/brand). Product marks belong to their respective owners.
