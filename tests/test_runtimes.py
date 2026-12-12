from importlib.util import find_spec
from unittest.mock import patch
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import modu_sync as m


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.env = {"DSH_HOME":str(self.home/"custom-dsh"), "DSH_AGENTS_HOME":str(self.home/"custom-agents")}
        self.specs = m.locations(self.home,self.env)
        self.manager = m.Manager(self.specs)

    def write(self,path,text):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(text,encoding="utf-8")

    def install(self,*ids):
        for rt in ids:
            marker=self.specs[rt]["markers"][0]
            if marker.suffix==".json":
                self.write(marker,"{}")
            else:
                marker.mkdir(parents=True,exist_ok=True)

    def test_detection_is_independent_of_shared_folders(self):
        self.assertEqual(set(self.specs), set(m.NAMES))
        self.assertNotIn("codebuddy",self.specs)
        (self.home/".codebuddy").mkdir()
        (self.home/".agents"/"skills").mkdir(parents=True)
        self.assertTrue(all(r["status"]=="absent" for r in self.manager.inspect().values()))
        for path in (".gemini/antigravity-cli/skills", ".codex/skills", ".config/opencode", ".cline/data/settings",
                     ".dsh/profiles/web", ".qwen", ".vscode/extensions/saoudrizwan.claude-dev-test"):
            (self.home/path).mkdir(parents=True)
        self.assertTrue(all(r["status"]=="absent" for r in self.manager.inspect().values()))
        self.assertFalse(self.manager.plan([],True)["actions"])
        self.install("antigravity")
        result = self.manager.inspect()
        self.assertEqual([r for r,v in result.items() if v["status"]=="ready"],["antigravity"])

    def test_detection_is_read_only_and_separates_installation_from_profile(self):
        for spec in self.specs.values():
            spec["app_paths"]=[]
        cline=self.specs["cline-desktop"]
        installed=self.home/"applications"/"Cline Desktop"
        self.write(installed,"app")
        cline["app_paths"]=[installed]
        self.install("deepseek")
        self.write(self.specs["opencode"]["config"],"{}")  # Shared with the CLI.
        before=set(self.home.rglob("*"))
        with patch.object(m,"windows_start_apps",return_value=set()), patch.object(self.manager,"inspect",side_effect=AssertionError):
            result={r["id"]:r for r in self.manager.detect()["runtimes"]}
            self.assertEqual(result["cline-desktop"]["status"],"installed")
            self.assertIsNone(result["cline-desktop"]["profile"])
            self.assertEqual(result["deepseek"]["status"],"profile")
            self.assertEqual(result["opencode"]["status"],"absent")
            installed.unlink()
            self.assertFalse(any(r["status"]=="installed" for r in self.manager.detect()["runtimes"]))
        self.assertEqual(self.manager.pending,{})
        self.assertEqual(before-{installed},set(self.home.rglob("*")))
        self.assertEqual(self.manager.inspect()["cline-desktop"]["status"],"absent")

    def test_claude_profile_migration_and_packaged_localappdata(self):
        virtual = self.home/"sandbox-local"
        with patch.object(m.sys, "platform", "win32"):
            spec = m.locations(self.home, {"LOCALAPPDATA": str(virtual)})["claude-desktop"]
        filename = "claude_desktop_config.json"
        classic = spec["config"]
        self.write(classic, '{"mcpServers":{"old":{"command":"fixture"}}}')
        manager = m.Manager({"claude-desktop":spec})
        self.assertEqual(manager.inspect()["claude-desktop"]["file"],str(classic))
        packaged = self.home/"AppData"/"Local"/"Packages"/"claude_pzs8sxrjxfjjc"/"LocalCache"/"Roaming"/"Claude"/filename
        self.write(packaged,'{"mcpServers":{}}')
        preview = manager.plan([{"type":"MCP","rt":"claude-desktop","key":"new","config":{"command":"fixture"},
                                 "rev":"absent","enabled":True}],False)
        migrated = self.home/"AppData"/"Local"/"Claude-Data"/"claude_pzs8sxrjxfjjc"/filename
        self.write(migrated,'{"mcpServers":{"current":{"command":"fixture"}}}')
        self.assertTrue(manager.apply(preview["token"])["issues"])
        report = manager.inspect()["claude-desktop"]
        self.assertEqual(report["file"],str(migrated))
        self.assertEqual([r["key"] for r in report["rows"]],["current"])
        self.assertEqual(packaged.read_text(),'{"mcpServers":{}}')

    def test_zcode_user_settings_and_shared_precedence(self):
        self.install("zcode")
        spec = self.specs["zcode"]
        cfg, shared = spec["config"], spec["fallback"]
        self.write(cfg,'{"keep":2,"mcp":{"servers":{}}}')
        edit = {"rt":"zcode","type":"MCP","key":"remote","config":{"type":"http","url":"https://example.test/mcp"},
                "rev":"absent","enabled":True}
        plan = self.manager.plan([edit], False)
        self.assertEqual(len(plan["actions"]),1)
        original = '{"mcpServers":{"shared":{"command":"demo"},"preset":{"isBuiltin":true,"command":"host"}}}'
        self.write(shared,original)
        self.assertTrue(self.manager.apply(plan["token"])["issues"])
        row = self.manager.inspect()["zcode"]
        self.assertEqual(row["file"],str(shared))
        self.assertTrue(row["readOnly"])
        self.assertEqual([r["key"] for r in row["rows"]],["shared"])
        self.assertFalse(self.manager.plan([edit],False)["actions"])
        self.assertEqual(shared.read_text(),original)
        self.write(cfg,'{"keep":2,"mcp":{"servers":{"off":{"enabled":false,"command":"fixture"}}}}')
        report = self.manager.inspect()["zcode"]
        self.assertNotIn("readOnly",report)
        self.assertEqual([(r["key"],r["enabled"]) for r in report["rows"]],[("off",False)])
        result = self.manager.apply(self.manager.plan([edit],False)["token"])
        self.assertFalse(result["issues"])
        doc = json.loads(cfg.read_text())
        self.assertEqual(doc["keep"],2)
        self.assertEqual(doc["mcp"]["servers"]["remote"],{**edit["config"],"enabled":True})
        self.assertEqual(shared.read_text(),original)

    def test_shared_github_pat_is_scoped_to_selected_desktop_processes(self):
        self.install("codex","workbuddy")
        token = "github_pat_" + "X"*40
        with (patch.object(m, "github_desktop_binary", side_effect=lambda rt: self.home/(rt+".exe")),
              patch.object(m.Manager,"detect",return_value={"runtimes":[{"id":rt,"status":"installed"} for rt in ("codex","workbuddy")]}),
              patch.dict(m.os.environ, {"MODU_GITHUB_PAT":token, "GH_TOKEN":"other", "GITHUB_PAT_TOKEN":"old"}),
              patch.object(m.subprocess,"Popen") as launch):
            results=m.launch_github_hosts(self.manager,{"hosts":["workbuddy","codex"]})
            self.assertEqual([r["started"] for r in results],[True,True])
            for call,rt in zip(launch.call_args_list,["workbuddy","codex"]):
                env=call.kwargs["env"]
                self.assertEqual(call.args[0],[str(self.home/(rt+".exe"))])
                self.assertEqual(env[m.GITHUB_ENV[rt]],token)
                self.assertFalse(set(env) & (set(m.GITHUB_ENV.values())-{m.GITHUB_ENV[rt]}))
                self.assertNotIn("MODU_GITHUB_PAT",env)
                self.assertNotIn("GH_TOKEN",env)
            self.assertNotIn(token,json.dumps(results))
            self.assertEqual(m.os.environ["GITHUB_PAT_TOKEN"],"old")
            launch.reset_mock()
            for hosts in ([],["workbuddy","workbuddy"],["custom"],["antigravity"],["claude-desktop"],["zcode"],["deepseek"]):
                with self.assertRaises(ValueError):m.launch_github_hosts(self.manager,{"hosts":hosts,"pat":token})
            with self.assertRaises(ValueError):m.launch_github_hosts(self.manager,{"hosts":["codex"],"pat":"invalid"})
            launch.assert_not_called()
            self.write(self.specs["workbuddy"]["root"]/"plugins"/"configured-plugins.json",json.dumps(
                {"builtInMarketPlugins":[{"name":"github","marketplaceName":"codebuddy-plugins-official"}]}))
            self.assertFalse(m.launch_github_hosts(self.manager,{"hosts":["workbuddy"],"pat":token})[0]["started"])
            launch.assert_not_called()

    def test_github_stdio_offers_and_host_configs(self):
        tools = {name:str((self.home/name).resolve()) for name in ("github-mcp-server","docker")}
        with patch.object(m.shutil,"which",side_effect=tools.get):
            server=m.github_local_server()
            self.assertEqual(server,{"command":tools["github-mcp-server"],"args":["stdio"],"kind":"binary"})
            del tools["github-mcp-server"]
            self.assertIsNone(m.github_local_server())
            tools.clear()
            self.assertIsNone(m.github_local_server())
        hosts = ("claude-desktop","deepseek","zcode","cline-desktop","opencode")
        self.install(*hosts)
        config = {k:server[k] for k in ("command","args")}
        edits = [{"rt":rt,"type":"MCP","key":"github","rev":"absent","enabled":True,"portableInput":True,"config":config}
                 for rt in hosts]
        plan = self.manager.plan(edits,False)
        self.assertEqual(set(hosts),{a["rt"] for a in plan["actions"]})
        self.assertFalse(self.manager.apply(plan["token"])["issues"])
        inventory = self.manager.inspect()
        for rt in hosts:
            row = next(r for r in inventory[rt]["rows"] if r["key"]=="github")
            self.assertEqual(m.portable(row["config"],inventory[rt]["format"]),[config["command"],*config["args"]])

    def test_registered_user_plugins_and_host_defaults(self):
        self.install("codex","workbuddy")
        codex=self.specs["codex"];work=self.specs["workbuddy"]["root"];root=work/"plugins"
        self.write(codex["config"],'[plugins."auto@team"]\nenabled = true\n[plugins."notes@team"]\nenabled = false\n[plugins."seed@openai-bundled"]\nenabled = true')
        for name,market in [("notes","team"),("seed","openai-bundled"),("uninstalled","team")]:
            self.write(codex["root"]/"plugins"/"cache"/market/name/"1"/".codex-plugin"/"plugin.json","{}")
        self.write(codex["root"]/"plugins"/"cache"/"team"/"auto"/"1"/".codex-plugin"/"plugin.json",'{"source":"builtin"}')
        installed={}
        for name,market in [("notes","team"),("unknown","team"),("preset","team"),("seed","workbuddy-builtin")]:
            path=root/"cache"/market/name/"1"
            self.write(path/".codebuddy-plugin"/"plugin.json","{}")
            installed[name+"@"+market]=[{"installPath":str(path),"scope":"user"}]
        self.write(root/"installed_plugins.json",json.dumps({"plugins":installed}))
        self.write(root/"configured-plugins.json",json.dumps({"builtInMarketPlugins":[{"name":"preset","marketplaceName":"team"}]}))
        self.write(work/"settings.json",json.dumps({"enabledPlugins":{"notes@team":True}}))
        inventory=self.manager.inspect()
        self.assertEqual([(r["name"],r["enabled"]) for r in inventory["codex"]["rows"]],[("notes",False)])
        rows={r["name"]:r for r in inventory["workbuddy"]["rows"]}
        self.assertEqual(set(rows),{"notes","unknown"});self.assertTrue(rows["notes"]["enabled"])
        self.assertIs(rows["unknown"]["enabledKnown"],False)
        request={**rows["notes"],"rt":"workbuddy","enabled":False}
        self.assertFalse(self.manager.plan([request],False)["actions"])

    def test_workbuddy_account_conflict_never_means_uninstalled(self):
        self.install("workbuddy")
        work=self.specs["workbuddy"]["root"]
        root=work/"plugins"
        path=root/"cache"/"team"/"notes"/"1"
        self.write(path/".codebuddy-plugin"/"plugin.json","{}")
        self.write(root/"installed_plugins.json", json.dumps({"plugins":{
            "notes@team":[{"scope":"user","installPath":str(path)}]}}))
        self.write(root/"configured-plugins.json",'{"builtInMarketPlugins":[]}')
        self.write(work/"settings.json",'{"enabledPlugins":{"notes@team":false}}')
        self.write(work/"plugin-account-state"/"a.json",
                   '{"plugins":{"notes@team":{"enabled":true},"missing@team":{"enabled":true}}}')
        rows=self.manager.inspect()["workbuddy"]["rows"]
        self.assertEqual([r["name"] for r in rows],["notes"])
        self.assertTrue(rows[0]["accountOverride"])
        self.assertFalse(rows[0]["enabledKnown"])

    def test_antigravity_user_flags_override_manifest_presence(self):
        self.install("antigravity")
        root=self.specs["antigravity"]["root"]
        for name in ("on","off","review","unspecified"):
            self.write(root/"plugins"/name/"plugin.json","{}")
        self.write(root/"config.json",json.dumps({"plugins":{
            "on":{"enabled":True},"off":{"enabled":False},
            "review":{"enabled":True,"disabledForReview":True}}}))
        self.write(root/"mcp_config.json",'{"mcpServers":{"pause":{"command":"node","disabled":true}}}')
        rows={r["name"]:r for r in self.manager.inspect()["antigravity"]["rows"]}
        self.assertFalse(rows["unspecified"]["enabledKnown"])
        self.assertTrue(rows["on"]["enabled"])
        for name in ("off","review","pause"):
            self.assertFalse(rows[name]["enabled"])
            self.assertTrue(rows[name].get("enabledKnown",True))

    def test_permission_errors_are_inconclusive(self):
        blocked=self.home/"restricted"
        with patch.object(Path,"stat",side_effect=PermissionError):
            self.assertEqual(m.first_marker([blocked]),(None,True))

    def test_all_builtin_targets_roundtrip_and_idempotence(self):
        self.install(*self.specs)
        for rt,spec in self.specs.items():
            spec["root"].mkdir(parents=True,exist_ok=True)
            if spec["config"] and rt!="deepseek":
                self.write(spec["config"],"" if spec["format"]=="toml" else "{}")
        self.write(self.specs["workbuddy"]["config"],'{"mcpServers":{"portable":{"command":"fixture","args":["demo"]}}}')
        skill=(self.specs["workbuddy"]["root"]/"skills")/"demo"/"SKILL.md"
        self.write(skill,"---\nname: demo\ndescription: fixture\n---\nExample")
        mgr=m.Manager(self.specs)
        p=mgr.plan([],True)
        self.assertTrue(all(r["status"]=="ready" for r in p["runtimes"]))
        self.assertEqual({a["rt"] for a in p["actions"] if a["type"]=="MCP"},
                         {rt for rt,s in self.specs.items() if s["config"] and rt!="workbuddy"})
        self.assertEqual(mgr.apply(p["token"])["issues"],[])
        self.assertEqual(mgr.plan([],True)["actions"],[])
        self.assertIn("portable",m.load_config(self.specs["cline-desktop"])["servers"])
        desktop=self.specs["deepseek"]["config"]
        self.assertEqual(desktop.parent.name,"desktop")
        self.assertFalse((self.specs["deepseek"]["root"]/"skills"/"demo").exists())
        raw=desktop.read_text()
        self.assertIn(m.DSH_PLUGIN,raw)
        self.assertEqual(m.desktop_patch_parts(raw)[1]["portable"]["transport"],"stdio")
        row=next(r for r in mgr.inspect()["deepseek"]["rows"] if r["type"]=="MCP")
        edit={**row,"rt":"deepseek","enabled":False}
        self.assertEqual(mgr.apply(mgr.plan([edit],False)["token"])["issues"],[])
        self.assertTrue(m.load_config(self.specs["deepseek"])["servers"]["portable"]["disabled"])

    @unittest.skipUnless(find_spec("yaml"),"existing YAML requires PyYAML")
    def test_deepseek_preserves_external_settings_and_blocks_collisions(self):
        self.install("deepseek","workbuddy")
        base="# Keep my preferences\n- id: mcp-manager\n  config:\n    servers:\n      protected: {command: personal}\n"
        cfg=self.specs["deepseek"]["config"]
        self.write(cfg,base)
        self.write(self.specs["workbuddy"]["config"],'{"mcpServers":{"ok":{"command":"hello"},"protected":{"command":"other"}}}')
        p=self.manager.plan([],True)
        self.assertEqual([a["key"] for a in p["actions"]],["ok"])
        self.assertFalse(self.manager.apply(p["token"])["issues"])
        self.assertTrue(cfg.read_text().startswith(base))
        self.assertEqual(self.manager.plan([],True)["actions"],[])
        self.assertFalse((self.specs["deepseek"]["root"]/"modu-mcp.patch.yml").exists())
        with patch.dict("sys.modules",{"yaml":None}):
            self.assertTrue(self.manager.inspect()["deepseek"]["issues"])

    def test_deepseek_skips_flat_skills_and_preserves_unmanaged_patch(self):
        self.install("deepseek")
        spec=self.specs["deepseek"]
        self.write(spec["config"],"mapping: unsupported\n")
        self.write(spec["root"]/"skills"/"quick.md","flat skill")
        record=self.manager.inspect()["deepseek"]
        self.assertTrue(record["issues"])
        self.assertEqual(record["rows"],[])
        self.assertEqual(self.manager.plan([],True)["actions"],[])
        self.assertEqual(spec["config"].read_text(),"mapping: unsupported\n")

    def test_only_plugin_packages_and_mcp_enter_the_inventory(self):
        self.install("antigravity")
        root = self.specs["antigravity"]["root"]
        files = {
            "plugins/team/.antigravity-plugin/plugin.json": "{}",
            "plugins/team/skills/bundled/SKILL.md": "# Bundled",
            "plugins/team/hooks/hooks.json": "{}",
            "plugins/preset/plugin.json": '{"source":"builtin"}',
            "skills/personal/SKILL.md": "# Personal",
            "commands/hello.md": "# Hello",
            "agents/example.md": "# Agent",
            "rules/example.md": "# Rule",
            "hooks/hooks.json": "{}",
            "mcp_config.json": '{"mcpServers":{"demo":{"command":"sample"}}}',
        }
        for path, contents in files.items():
            self.write(root/path, contents)
        self.assertEqual({(r["type"],r["name"]) for r in self.manager.inspect()["antigravity"]["rows"]},
                         {("Plugin","team"),("MCP","demo")})
        stale = [{"rt":"antigravity", "type":kind, "key":key, "enabled":False} for kind,key in [
            ("Plugin","plugins/team/.antigravity-plugin/plugin.json"),("Skill","skills/personal/SKILL.md"),
            ("Command","commands/hello.md"),("Hook","hooks/hooks.json"),("Agent","agents/example.md"),
            ("Rule","rules/example.md")]]
        plan = self.manager.plan(stale,True)
        self.assertEqual(self.manager.apply(plan["token"])["done"],[])
        for path, contents in files.items():
            self.assertEqual((root/path).read_text(), contents)

    def test_builtin_mcp_is_never_a_source_or_a_target(self):
        self.install("antigravity","cline-desktop")
        source=self.specs["antigravity"]["config"]
        target=self.specs["cline-desktop"]["config"]
        self.write(source,json.dumps({"mcpServers":{"a":{"command":"fixture"},"b":{"command":"other"}}}))
        protected={"command":"host","isBuiltin":True}
        self.write(target,json.dumps({"mcpServers":{"a":protected}}))
        self.specs["workbuddy"]["root"].mkdir()
        stale={"rt":"cline-desktop","type":"MCP","key":"a","enabled":False,"config":{"command":"host"},"rev":"old"}
        plan=self.manager.plan([stale],True)
        self.assertFalse(any(a["rt"]=="cline-desktop" and a["key"]=="a" for a in plan["actions"]))
        self.assertTrue(any(a["key"]=="b" for a in plan["actions"]))
        self.write(source,json.dumps({"mcpServers":{"a":{"command":"fixture"},"b":{"command":"/app/plugins/workbuddy-builtin/bin/server"}}}))
        result=self.manager.apply(plan["token"])
        self.assertFalse(any(a["key"]=="b" for a in result["done"]))
        self.assertEqual(m.load_config(self.specs["cline-desktop"])["servers"],{"a":protected})

    def test_custom_adapters_require_explicit_desktop_scope(self):
        manifest=self.home/"runtimes.json"
        base={"root":str(self.home/"ext"),"config":str(self.home/"ext"/"config.json")}
        self.write(manifest,json.dumps({"runtimes":[dict(base,id="unknown"),dict(base,id="vscode",platform="desktop"),
                   dict(base,id="editor",platform="desktop",kind="ide"),dict(base,id="ide-alias",name="Cursor",platform="desktop",kind="standalone-agent"),
                   dict(base,id="local-app",platform="desktop",kind="standalone-agent")]}))
        specs=m.configured_specs(self.home,manifest)
        self.assertEqual(set(specs)-set(m.NAMES),{"local-app"})

    def test_no_write_after_desktop_marker_disappears(self):
        self.install("workbuddy","codex")
        self.write(self.specs["workbuddy"]["config"],'{"mcpServers":{"a":{"command":"demo"}}}')
        plan=self.manager.plan([],True)
        self.specs["codex"]["markers"][0].unlink()
        self.assertFalse(self.manager.apply(plan["token"])["done"])
        self.assertFalse(self.specs["codex"]["config"].exists())


if __name__=="__main__":
    unittest.main()
