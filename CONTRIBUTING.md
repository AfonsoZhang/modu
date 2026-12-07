# Contributing to Modu

Use Python 3.11+ for the local bridge and build, and Node.js 22 for frontend tests. All development commands run from the repository root. PyYAML is optional at runtime and required for tests that read existing DeepSeek YAML patches. Install it with `python -m pip install PyYAML`.

## Where to change things

| Path | Responsibility |
| --- | --- |
| `web/app.js`, `web/styles.css`, `web/index.html` | Workspace navigation, forms, filtering and the application layout |
| `web/model.js` | Runtime bindings, inventory and backup validation |
| `web/directories.js` | Browser-authorized directory access and reversible enable/disable operations |
| `web/sync.js` | Sync requests, local baseline tracking, conflict display and optional automatic application |
| `modu_sync.py` | Runtime discovery, native config formats, planning and applying filesystem changes, and the loopback HTTP service |
| `scripts/build.py` | Offline HTML assembly and runtime ZIP packaging |
| `tests/` | Temporary runtime fixtures and frontend workflow checks |

## Before submitting a change

Build and run the test commands in the [README](README.md). For a new runtime, first check whether its configuration works with an existing adapter. Native format changes should include a synthetic fixture covering discovery, writeback, a second sync with no remaining changes, and preservation of unrelated settings. Use temporary roots for filesystem tests.

For an interface change, open the app with `python modu_sync.py` and exercise the affected workflow. The Node.js tests simulate the document and storage APIs. A browser check covers layout, native file dialogs and browser permissions.

Keep a pull request focused on one change. State which runtimes and operating systems you tested. For a bug report, provide the runtime name, a minimal synthetic configuration, the expected result and the observed result. Replace credentials, private paths and personal workspace data before sharing a report.

## Distribution

Edit the sources in `web/` and the Python bridge. Rebuild with `python scripts/build.py`. The generated ZIP contains the offline page, local bridge, Windows launcher, sample runtime manifest, README and license. Generated files belong in `dist/`, which Git ignores.
