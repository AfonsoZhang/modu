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

### Codex remote plugins

Modu reads local Codex registrations and checks remote install markers against versioned plugin manifests and applicable app declarations. It skips known defaults and bare caches. An installation record does not establish account authorization. Update both the launcher and the HTML when upgrading.

Verified Gmail installations in Codex and Antigravity share one row. Similarly named custom packages remain separate without evidence of a common identity. Selecting a cell reveals its source. Conflicting WorkBuddy account and global settings leave activation unconfirmed while retaining installation status.

### Compare installations across hosts

Both the table and cards show every detected desktop host for each extension. Selecting **All extensions** clears all filters. Choose a host and the missing status to find extensions absent from its local inventory. Clicking a status opens the evidence and any available official installation links. Viewing a cell never creates a binding.

Installed plugins still count when disabled. Configured MCP services are listed separately and are not tested for connectivity. Local edits awaiting sync do not count as new installations. Missing entries are only reported against readable inventories. [Claude plugins follow the signed-in account](https://support.claude.com/en/articles/13837440-use-plugins-in-claude), so Modu links to [Claude Customize](https://claude.ai/customize) for verification and reads MCP configuration locally.

## Shared GitHub authorization

Open **添加扩展 → GitHub 官方扩展**. Reuse a local GitHub CLI login or enter a GitHub PAT once. Modu verifies the account, initializes the official hosted MCP service and checks its tool list before saving the authorization. If GitHub rejects the existing login, use a PAT with access to the required repositories.

Select detected desktop hosts and stage the configuration, then review and apply the sync plan. Codex Desktop, WorkBuddy, Antigravity App, Claude Desktop, ZCode, DeepSeek Harness, Cline Desktop and OpenCode Desktop can use this route. Each host calls the bundled stdio adapter, which connects directly to GitHub's hosted MCP endpoint over HTTPS. Keep the Modu launcher at the same path. The management page can be closed.

Modu stores its shared PAT in Windows Credential Manager or macOS Keychain through Git's wincred or osxkeychain helper. When reusing a GitHub CLI login, Modu stores the account name and retrieves its credential by name. Host configurations and workspace backups contain the adapter command. Disconnecting or switching accounts stops subsequent requests from an old session. Restart its MCP service to adopt the change. Requests already sent may complete.

Select a previous Modu GitHub container binding to migrate it to the direct connection while preserving its key and enabled state. The optional host marketplace flows remain available. Native OAuth is managed by the host. A saved PAT can also be passed to the official WorkBuddy plugin or Codex in API-key mode by explicitly launching that app through Modu.

[Official GitHub MCP server](https://github.com/github/github-mcp-server#remote-github-mcp-server) · [Git credential helpers](https://git-scm.com/doc/credential-helpers.html)

## Sync

Startup and refresh load user extensions into the catalog in memory, preserving pending edits. Select **同步所有运行环境** to reconcile or distribute changes. Each extension can have a different state in each runtime. Preview the proposed changes before applying them. Enable the one-click option to apply conflict-free changes on the next sync.

MCP distribution supports compatible stdio commands and arguments. The sync report identifies incompatible definitions and conflicts. The GitHub installation flow uses each supported host’s official marketplace.

To register another compatible runtime, copy `modu-runtimes.example.json` to `modu-runtimes.json`, edit the local paths and restart the launcher. The supported configuration shapes are `mcpServers` JSON/JSONC, `mcp_servers` TOML and OpenCode MCP JSON/JSONC.

| Desktop application | Managed user extensions |
| --- | --- |
| Codex Desktop, WorkBuddy | MCP and registered user plugins. Plugin state is managed in the host app. |
| OpenCode Desktop, Antigravity App | MCP and supported plugin manifests |
| DeepSeek Harness Desktop | External bundles registered in the desktop profile with installed manifests and MCP services registered through the official MCP Manager |
| Claude Desktop, Cline Desktop | MCP |
| ZCode | Registered plugins with installed manifests and user MCP servers. An active shared fallback is inventoried read-only. |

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
