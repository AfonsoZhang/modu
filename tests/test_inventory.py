import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import modu_sync as m


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.specs = m.locations(self.home, {})
        self.manager = m.Manager(self.specs)

    def write(self, path, obj):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj), encoding="utf-8")

    def install(self, *ids):
        for rt in ids:
            marker = self.specs[rt]["markers"][0]
            if marker.suffix == ".json":
                self.write(marker, {})
            else:
                marker.mkdir(parents=True, exist_ok=True)

    def servers(self, rt, services):
        self.write(self.specs[rt]["config"], {"mcpServers": services})

    def test_inventory_capability_distinguishes_mcp_only_and_absent_profiles(self):
        self.install("codex","zcode","deepseek","antigravity","workbuddy","claude-desktop","cline-desktop")
        with patch.object(m, "windows_start_apps", return_value=set()):
            detected = self.manager.detect()
        plan = self.manager.plan([], False)
        for report in (detected, plan, self.manager.apply(plan["token"])):
            supported = {r["id"] for r in report["runtimes"] if r["pluginInventory"]}
            self.assertEqual(supported, {"codex","zcode","deepseek","antigravity","workbuddy"})

    def test_bundled_node_repl_never_listed_imported_or_shared(self):
        self.install("workbuddy","antigravity")
        win = r"C:\Program Files\WindowsApps\OpenAI.Codex_123\app\resources\cua_node\bin\node_repl.exe"
        mac = "/Applications/Codex.app/Contents/Resources/cua_node/bin/node_repl"
        self.assertTrue(m.host_mcp({"command": [mac]}))
        self.assertTrue(m.host_mcp({"command":"env", "args":[mac]}))
        self.servers("workbuddy", {"node_repl":{"command":win}})
        record = self.manager.inspect()["workbuddy"]
        self.assertEqual(record["excludedMcp"], ["node_repl"])
        self.assertFalse(record["rows"])
        self.assertFalse(self.manager.plan([], True)["actions"])
        imported = {"type":"MCP", "rt":"antigravity", "key":"renamed", "enabled":True,
                    "rev":m.MISSING, "config":{"command":win}}
        self.assertFalse(self.manager.plan([imported],False)["actions"])
        self.servers("antigravity", {"node_repl":{"command":"/opt/custom/node_repl"}})
        self.assertEqual(self.manager.inspect()["antigravity"]["rows"][0]["key"],"node_repl")
        self.assertFalse(self.manager.plan([], True)["actions"])  # preserve reserved target key

    def test_marketplace_requires_matching_install_identity(self):
        self.install("antigravity")
        root = self.specs["antigravity"]["root"]
        official, partner = "antigravity-plugins-official", "antigravity-plugins-partners"
        for name in ("gmail","figma","other","untracked"):
            self.write(root/"plugins"/name/"plugin.json", {"name":name})
        self.write(root/"config.json", {"plugins":{
            "gmail":{"installedFrom":{"marketplace":official, "id":official+"/plugin/gmail"}},
            "figma":{"installedFrom":{"marketplace":partner, "id":partner+"/plugin/figma"}},
            "other":{"installedFrom":{"marketplace":official, "id":official+"/plugin/gmail"}},
        }})
        rows = self.manager.inspect()["antigravity"]["rows"]
        self.assertEqual({r["name"]:r.get("sourceMarket") for r in rows},
                         {"gmail":official, "figma":partner, "other":None, "untracked":None})

    def test_zcode_requires_user_registration_and_matching_cached_manifest(self):
        self.install("zcode")
        spec = self.specs["zcode"]
        root = spec["root"]/"cli"/"plugins"
        records = []
        for name in ("on","off","workspace","bundled","cache","suppressed","missing","mismatch","outside"):
            package = (self.home if name=="outside" else root/"cache")/"market"/name/"1.0"
            if name!="missing":
                self.write(package/".zcode-plugin"/"plugin.json", {
                    "name":"other" if name=="mismatch" else name, "isBuiltin":name=="bundled"})
            if name!="cache":
                records.append({"id":name+"@market", "name":name, "installPath":str(package),
                                "scope":"workspace" if name=="workspace" else "user"})
        self.write(root/"installed_plugins.json", {"plugins":records})
        self.write(spec["config"], {"plugins":{"enabledPlugins":{"on@market":True, "off@market":False},
                                                "suppressedBuiltins":["suppressed@market"]}})
        self.write(spec["fallback"], {"mcpServers":{"shared":{"command":"test"}}})
        report = self.manager.inspect()["zcode"]
        self.assertFalse(report["issues"])
        self.assertEqual({r["key"]:r["enabled"] for r in report["rows"] if r["type"]=="Plugin"},
                         {"plugins/on@market":True, "plugins/off@market":False})

    def test_deepseek_requires_external_dependency_with_dsh_bundle_metadata(self):
        self.install("deepseek")
        profile = self.specs["deepseek"]["config"].parent
        installed = ("@deepseek-ai/dsh-base","@demo/external","disabled","transitive","builtin","utility","mismatch")
        for name in installed:
            self.write(profile/"node_modules"/name/"package.json", {
                "name":"other" if name=="mismatch" else name, "bundled":name=="builtin",
                "dsh":{} if name=="utility" else {"bundle":{"patch":"./config.yml"}}})
        self.write(profile/"package.json", {
            "dependencies":{name:"1" for name in (*installed,"missing","../bad") if name!="transitive"},
            "dsh":{"profile":{"bundles":["@deepseek-ai/dsh-base","@deepseek-ai/dsh-web-app","@demo/external"]}}})
        report = self.manager.inspect()["deepseek"]
        self.assertFalse(report["issues"])
        self.assertEqual({r["name"]:r["enabled"] for r in report["rows"]}, {"@demo/external":True,"disabled":False})
        self.assertFalse(self.manager.plan([], True)["actions"])

    def test_share_revalidates_every_source_and_still_applies_unrelated_services(self):
        self.install("workbuddy","antigravity","cline-desktop")
        initial = {"shared":{"command":"demo"}, "other":{"command":"portable"}}
        for rt in ("workbuddy","antigravity"):
            self.servers(rt, initial)
        plan = self.manager.plan([], True)
        self.assertEqual(len(plan["actions"]),2)
        self.servers("antigravity", {**initial,"shared":{"command":"demo","env":{"LOCAL":"value"}}})
        result = self.manager.apply(plan["token"])
        self.assertEqual([r["key"] for r in result["done"]], ["other"])
        self.assertEqual([r["key"] for r in result["issues"]], ["shared"])
        self.assertIn("来源", result["issues"][0]["text"])
        self.assertEqual(set(m.load_config(self.specs["cline-desktop"])["servers"]), {"other"})
        self.assertFalse(self.manager.plan([], True)["actions"])

    def test_apply_reports_lost_sources_targets_and_newly_reserved_services(self):
        self.install("workbuddy","antigravity","cline-desktop")
        for rt in ("workbuddy","antigravity"):
            self.servers(rt, {"demo":{"command":"cmd"}})
        plan = self.manager.plan([], True)
        self.servers("antigravity", {})
        result = self.manager.apply(plan["token"])
        self.assertFalse(result["done"])
        self.assertIn("来源", result["issues"][0]["text"])
        plan = self.manager.plan([], True)
        self.servers("antigravity", {"demo":{"isBuiltin":True}})
        self.specs["cline-desktop"]["markers"][0].rmdir()
        result = self.manager.apply(plan["token"])
        self.assertFalse(result["done"])
        errors = {r["rt"]:r["text"] for r in result["issues"]}
        self.assertIn("目标", errors["cline-desktop"])
        self.assertIn("保留", errors["antigravity"])
        self.assertFalse(self.specs["cline-desktop"]["config"].exists())


if __name__ == "__main__":
    unittest.main()
