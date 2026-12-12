import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import modu_sync as m


class RemotePluginTests(unittest.TestCase):
    market = "openai-curated-remote"

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.market_root = self.root / "plugins" / "cache" / self.market

    @staticmethod
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def package(self, slug, display=None, version="1.2.0", *, kind="connector_1p", builtin=False):
        package = self.market_root / slug
        remote_id = ("plugin_" + kind if kind else "Plugin") + "_" + "a" * 32
        marker = {"schema_version": 1, "remote_plugin_id": remote_id}
        self.write(package / ".codex-remote-plugin-install.json", marker)
        folder = package / version
        manifest = {"name": slug, "version": version, "interface": {"displayName": display or slug}}
        if builtin:
            manifest["isBundled"] = True
        if kind:
            manifest["apps"] = "./.app.json"
            app_id = "connector_" + "b" * 32 if kind == "connector_1p" else remote_id.removeprefix("plugin_")
            self.write(folder / ".app.json", {"apps": {slug: {"id": app_id}}})
        else:
            manifest["skills"] = "./skills/"
        self.write(folder / ".codex-plugin" / "plugin.json", manifest)
        return folder

    def scan(self):
        return m.codex_remote_plugins({"root": self.root})

    def test_remote_identity_is_recorded_without_disclosing_account_or_path(self):
        self.package("github", "GitHub", "0.1.2-123abcd")
        self.package("figma", "Figma", kind="connector")
        self.package("app-" + "a" * 32, "Example", kind="asdk_app")
        self.package("research", "Research tools", kind="")
        rows, excluded = self.scan()
        self.assertEqual({r["name"] for r in rows}, {"GitHub", "Figma", "Example", "Research tools"})
        self.assertFalse(excluded)
        for row in rows:
            self.assertEqual(row["type"], "Plugin")
            self.assertEqual(row["sourceMarket"], self.market)
            self.assertFalse(row["enabledKnown"])
            self.assertEqual(row["key"], row["path"])
            self.assertTrue(row["key"].endswith("@" + self.market))
        payload = json.dumps(rows)
        self.assertNotIn("plugin_connector_", payload)
        self.assertNotIn("plugin_asdk_app_", payload)
        self.assertNotIn("0.1.2-123abcd", payload)
        self.assertNotIn(str(self.root), payload)

    def test_cached_versions_do_not_inflate_install_count(self):
        self.package("document-tools", version="1.0.0")
        self.package("document-tools", version="2.0.0")
        unregistered = self.package("cached-only")
        (unregistered.parent / ".codex-remote-plugin-install.json").unlink()
        self.package("incomplete").joinpath(".app.json").unlink()
        self.package("unfinished").joinpath(".codex-plugin", "plugin.json").write_text("{", encoding="utf-8")
        self.package("unknown-schema").parent.joinpath(".codex-remote-plugin-install.json").write_text(
            '{"schema_version":2}', encoding="utf-8")
        self.package(".staging")
        self.package("staging", version=".tmp")
        self.package("app-" + "b" * 32, kind="asdk_app")
        bad = self.package("mismatch")
        self.write(bad / ".app.json", {"apps": {"other": {"id": "connector_" + "a" * 32}}})
        wrong_version = self.package("wrong-version")
        self.write(wrong_version / ".codex-plugin" / "plugin.json", {"name": "wrong-version", "version": "1.0.0"})
        rows, excluded = self.scan()
        self.assertEqual([r["name"] for r in rows], ["document-tools"])
        self.assertFalse(excluded)

    def test_inventory_discovers_remote_apps_even_without_toml_registration(self):
        self.package("gmail", "Gmail")
        self.package("sites")
        self.write(self.root/".codex-global-state.json", {})
        spec=m.locations(self.root.parent, {"CODEX_HOME": str(self.root)})["codex"]
        manager=m.Manager({"codex":spec})
        report=manager.inspect()["codex"]
        self.assertEqual([r["name"] for r in report["rows"]], ["Gmail"])
        self.assertIn("plugins/sites@openai-curated-remote",report["excluded"])
        self.assertEqual(manager.plan([],True)["actions"],[])
        (self.market_root/"gmail"/".codex-remote-plugin-install.json").unlink()
        self.assertEqual(manager.inspect()["codex"]["rows"],[])

    def test_defaults_do_not_become_user_plugins(self):
        self.package("sites")
        self.package("plugin-management")
        self.package("example", builtin=True)
        internal = self.package("internal")
        self.write(internal / ".app.json", {"apps": {"internal": {"id": "connector_openai_example"}}})
        rows, excluded = self.scan()
        self.assertEqual(rows, [])
        self.assertEqual(set(excluded), {"plugins/" + slug + "@" + self.market
                                         for slug in ("sites", "plugin-management", "example")})

    def test_linked_cache_is_not_traversed(self):
        folder = self.package("linked")
        moved = self.root / "other"
        folder.rename(moved)
        try:
            folder.symlink_to(moved, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.scan(), ([], []))
