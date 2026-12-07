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
        self.assertFalse(self.manager.plan([],True,skills=True)["actions"])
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

    def test_registered_user_plugins_and_host_defaults(self):
        self.install("codex","workbuddy")
        codex=self.specs["codex"];work=self.specs["workbuddy"]["root"];root=work/"plugins"
        self.write(codex["config"],'[plugins."notes@team"]\nenabled = false\n[plugins."seed@openai-bundled"]\nenabled = true')
        for name,market in [("notes","team"),("seed","openai-bundled"),("uninstalled","team")]:
            self.write(codex["root"]/"plugins"/"cache"/market/name/"1"/".codex-plugin"/"plugin.json","{}")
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
        skill=self.specs["workbuddy"]["dirs"]["skills"]/"demo"/"SKILL.md"
        self.write(skill,"---\nname: demo\ndescription: fixture\n---\nExample")
        mgr=m.Manager(self.specs)
        p=mgr.plan([],True,skills=True)
        self.assertTrue(all(r["status"]=="ready" for r in p["runtimes"]))
        self.assertEqual({a["rt"] for a in p["actions"] if a["type"]=="MCP"},
                         {rt for rt,s in self.specs.items() if s["config"] and rt!="workbuddy"})
        self.assertEqual(mgr.apply(p["token"])["issues"],[])
        self.assertEqual(mgr.plan([],True,skills=True)["actions"],[])
        self.assertIn("portable",m.load_config(self.specs["cline-desktop"])["servers"])
        desktop=self.specs["deepseek"]["config"]
        self.assertEqual(desktop.parent.name,"desktop")
        self.assertTrue((self.specs["deepseek"]["dirs"]["shared-skills"]/"demo"/"SKILL.md").is_file()
                        or (self.specs["deepseek"]["dirs"]["skills"]/"demo"/"SKILL.md").is_file())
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

    def test_deepseek_shared_flat_skills_and_unmanaged_patch(self):
        self.install("deepseek")
        spec=self.specs["deepseek"]
        self.write(spec["config"],"mapping: unsupported\n")
        self.write(spec["dirs"]["shared-skills"]/"quick.md","flat skill")
        self.write(spec["dirs"]["skills"]/"junk"/"nested"/"SKILL.md","not a DSH skill")
        r=self.manager.inspect()["deepseek"]
        self.assertTrue(r["issues"])
        self.assertEqual([(i["type"],i["name"]) for i in r["rows"]],[("Skill","quick")])
        self.assertEqual(self.manager.plan([],True,skills=True)["actions"],[])
        self.assertEqual(spec["config"].read_text(),"mapping: unsupported\n")

    def test_host_provenance_is_hidden_without_suppressing_user_copies(self):
        roots=self.specs["workbuddy"]
        seed=roots["dirs"]["skills"]/"supplied"/"notes"/"SKILL.md"
        custom=roots["dirs"]["skills"]/"mine"/"notes"/"SKILL.md"
        self.write(seed,"preinstalled")
        self.write(custom,"my local copy")
        self.write(roots["skill_index"],json.dumps({"results":[
            {"filePath":str(seed),"source":"builtin"},{"filePath":str(custom),"source":"userSettings"}]}))
        codex=self.specs["codex"]
        self.write(codex["dirs"]["codex-skills"]/".system"/"factory"/"SKILL.md","system")
        self.install("codex")
        snap=self.manager.inspect()
        self.assertEqual([r["key"] for r in snap["workbuddy"]["rows"]],["skills/mine/notes/SKILL.md"])
        self.assertEqual(snap["codex"]["rows"],[])
        self.assertNotIn("factory",[a["key"] for a in self.manager.plan([],True,skills=True)["actions"]])
        stale={"rt":"workbuddy","type":"Skill","key":"skills/supplied/notes/SKILL.md","enabled":False,"rev":"old"}
        self.assertEqual(self.manager.plan([stale],False)["issues"],[])
        self.assertEqual(self.manager.plan([stale],False)["actions"],[])
        self.assertEqual(seed.read_text(),"preinstalled")

    def test_same_name_host_skill_protects_target_and_shared_destination(self):
        codex=self.specs["codex"]
        self.write(codex["dirs"]["codex-skills"]/".system"/"review"/"SKILL.md","factory")
        self.write(self.specs["antigravity"]["dirs"]["skills"]/"review"/"SKILL.md","personal")
        self.install("antigravity","codex")
        self.specs["workbuddy"]["root"].mkdir()
        p=self.manager.plan([],False,skills=True)
        self.assertNotIn("codex",{a["rt"] for a in p["actions"]})
        self.assertTrue(any(a["rt"]=="workbuddy" for a in p["actions"]))
        self.assertEqual(self.manager.apply(p["token"])["issues"],[])
        self.assertFalse((codex["dirs"]["skills"]/"review").exists())

    def test_shared_host_copy_is_hidden_and_cannot_be_distributed(self):
        self.install("codex","deepseek","workbuddy")
        shared=self.specs["codex"]["dirs"]["skills"]
        self.specs["deepseek"]["dirs"]["shared-skills"]=shared
        seed=self.home/".cursor"/"skills-cursor"/"review"/"SKILL.md"
        alias=shared/"review"/"SKILL.md"
        self.write(alias,"factory\n")
        mgr=self.manager
        old=mgr.plan([],False,skills=True)
        self.assertTrue(old["actions"])
        self.write(self.specs["workbuddy"]["dirs"]["skills"]/"review"/"SKILL.md","independent")
        seed.parent.mkdir(parents=True)
        seed.write_bytes(b"factory\r\n")
        signatures={}
        snap=mgr.inspect(known_skills=signatures)
        self.assertIn("review",signatures)
        self.assertIn("skills/review/SKILL.md",snap["codex"]["excluded"])
        self.assertIn("shared-skills/review/SKILL.md",snap["deepseek"]["excluded"])
        self.assertIn(str(alias),snap["deepseek"]["excludedSkillFiles"])
        self.assertFalse(snap["codex"]["rows"])
        self.assertTrue(any(r["name"]=="review" for r in snap["workbuddy"]["rows"]))
        self.assertFalse(mgr.plan([],False,skills=True)["actions"])
        self.assertFalse(mgr.apply(old["token"])["done"])
        self.assertTrue(alias.is_file())

    def test_source_becoming_builtin_cancels_pending_copy_and_rename(self):
        work=self.specs["workbuddy"]
        other=self.specs["opencode"]
        self.install("opencode")
        source=work["dirs"]["skills"]/"demo"/"SKILL.md"
        self.write(source,"user")
        p=self.manager.plan([],False,skills=True)
        row=self.manager.inspect()["workbuddy"]["rows"][0]
        rename=self.manager.plan([{**row,"rt":"workbuddy","enabled":False}],False)
        self.write(work["skill_index"],json.dumps({"results":[{"source":"builtin","filePath":str(source)}]}))
        for plan in (p,rename):
            self.assertTrue(plan["actions"])
            self.assertEqual(self.manager.apply(plan["token"])["done"],[])
        self.assertTrue(source.is_file())
        self.assertFalse((other["dirs"]["skills"]/"demo").exists())

    def test_shared_alias_and_outside_index(self):
        wb=self.specs["workbuddy"]
        shared=self.specs["codex"]["dirs"]["skills"]
        factory=shared/"factory"/"SKILL.md"
        external=self.home/"app"/"skills"/"notes"/"SKILL.md"
        self.write(factory,"host")
        self.write(self.specs["antigravity"]["dirs"]["skills"]/"notes"/"SKILL.md","user")
        self.install("codex","antigravity")
        self.write(wb["skill_index"],json.dumps({"results":[{"source":"builtin","filePath":str(p)} for p in (external,factory)]}))
        plan=self.manager.plan([],False,skills=True)
        self.assertFalse(any(a["key"]=="factory" or a["rt"]=="workbuddy" for a in plan["actions"]))
        self.assertEqual(self.manager.apply(plan["token"])["issues"],[])
        self.assertFalse((wb["dirs"]["skills"]/"notes").exists())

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

    def test_user_package_cannot_carry_a_nested_preset(self):
        skill=self.specs["workbuddy"]["dirs"]["skills"]/"personal"
        self.write(skill/"SKILL.md","user")
        embedded=skill/"payload"/"factory"/"SKILL.md"
        self.write(embedded,"factory")
        self.write(self.specs["workbuddy"]["skill_index"],json.dumps({"results":[{"source":"builtin","filePath":str(embedded)}]}))
        dest=self.specs["opencode"]["root"]
        self.install("opencode")
        p=self.manager.plan([],False,skills=True)
        self.assertEqual(p["actions"],[])
        self.assertTrue(p["issues"])
        self.assertFalse((dest/"skills"/"personal").exists())


if __name__=="__main__":
    unittest.main()
