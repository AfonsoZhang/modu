import hashlib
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

    def test_detection_is_independent_of_shared_folders(self):
        self.assertEqual(set(self.specs), set(m.NAMES))
        self.assertNotIn("codebuddy",self.specs)
        (self.home/".codebuddy").mkdir()
        (self.home/".agents"/"skills").mkdir(parents=True)
        self.assertTrue(all(r["status"]=="absent" for r in self.manager.inspect().values()))
        (self.home/".gemini"/"antigravity-cli").mkdir(parents=True)
        result = self.manager.inspect()
        self.assertEqual([r for r,v in result.items() if v["status"]=="ready"],["antigravity"])

    def test_all_builtin_targets_roundtrip_and_idempotence(self):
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
        self.assertIn("portable",json.loads(self.specs["vscode"]["config"].read_bytes())["servers"])
        self.assertEqual(m.load_config(self.specs["copilot"])["servers"]["portable"]["tools"],["*"])
        self.assertTrue((self.specs["deepseek"]["dirs"]["skills"]/"demo"/"SKILL.md").is_file())
        patch=json.loads(self.specs["deepseek"]["config"].read_bytes())
        self.assertEqual(patch[0]["insert"][0]["name"],m.DSH_PLUGIN)
        self.assertEqual(patch[0]["insert"][0]["config"]["transport"],"stdio")
        row=next(r for r in mgr.inspect()["deepseek"]["rows"] if r["type"]=="MCP")
        edit={**row,"rt":"deepseek","enabled":False}
        self.assertEqual(mgr.apply(mgr.plan([edit],False)["token"])["issues"],[])
        self.assertTrue(json.loads(self.specs["deepseek"]["config"].read_bytes())[0]["insert"][0]["disabled"])

    def test_official_manifests_and_restricted_mcp(self):
        q=self.specs["qwen"]["root"]
        manifest=q/"extensions"/"my-ext"/"qwen-extension.json"
        self.write(manifest,'{"name":"my-ext"}')
        copilot=self.specs["copilot"]["config"]
        self.write(copilot,'{"mcpServers":{"restricted":{"type":"local","command":"x","tools":["read"]}}}')
        p=self.manager.plan([],True)
        self.assertEqual(p["actions"],[])
        self.assertIn("restricted",[i["key"] for i in p["issues"]])
        qrow=next(r for r in self.manager.inspect()["qwen"]["rows"] if r["type"]=="Plugin")
        self.assertEqual(self.manager.plan([{**qrow,"rt":"qwen","enabled":False}],False)["actions"],[])
        self.assertTrue(manifest.is_file())

    def test_deepseek_shared_flat_skills_and_unmanaged_patch(self):
        spec=self.specs["deepseek"]
        self.write(spec["config"],"- id: existing-external-plugin\n")
        self.write(spec["dirs"]["shared-skills"]/"quick.md","flat skill")
        self.write(spec["dirs"]["skills"]/"junk"/"nested"/"SKILL.md","not a DSH skill")
        r=self.manager.inspect()["deepseek"]
        self.assertTrue(r["issues"])
        self.assertEqual([(i["type"],i["name"]) for i in r["rows"]],[("Skill","quick")])
        self.assertEqual(self.manager.plan([],True,skills=True)["actions"],[])
        self.assertEqual(spec["config"].read_text(),"- id: existing-external-plugin\n")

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
        hermes=self.specs["hermes"]
        self.write(hermes["dirs"]["skills"]/"group"/"factory"/"SKILL.md","seed")
        md5=hashlib.md5(b"SKILL.mdseed",usedforsecurity=False).hexdigest()
        self.write(hermes["bundled_manifest"],"factory:"+md5)
        snap=self.manager.inspect()
        self.assertEqual([r["key"] for r in snap["workbuddy"]["rows"]],["skills/mine/notes/SKILL.md"])
        self.assertEqual(snap["codex"]["rows"],[])
        self.assertEqual(snap["hermes"]["rows"],[])
        self.assertNotIn("factory",[a["key"] for a in self.manager.plan([],True,skills=True)["actions"]])
        stale={"rt":"workbuddy","type":"Skill","key":"skills/supplied/notes/SKILL.md","enabled":False,"rev":"old"}
        self.assertEqual(self.manager.plan([stale],False)["issues"],[])
        self.assertEqual(self.manager.plan([stale],False)["actions"],[])
        self.assertEqual(seed.read_text(),"preinstalled")

    def test_same_name_host_skill_protects_target_and_shared_destination(self):
        codex=self.specs["codex"]
        self.write(codex["dirs"]["codex-skills"]/".system"/"review"/"SKILL.md","factory")
        self.write(self.specs["claude"]["dirs"]["skills"]/"review"/"SKILL.md","personal")
        self.write(self.specs["gemini"]["config"],"{}")
        self.specs["kimi"]["root"].mkdir()
        self.specs["workbuddy"]["root"].mkdir()
        p=self.manager.plan([],False,skills=True)
        self.assertNotIn("codex",{a["rt"] for a in p["actions"]})
        self.assertTrue(any(a["rt"]=="workbuddy" for a in p["actions"]))
        self.assertEqual(self.manager.apply(p["token"])["issues"],[])
        self.assertFalse((codex["dirs"]["skills"]/"review").exists())

    def test_source_becoming_builtin_cancels_pending_copy_and_rename(self):
        work=self.specs["workbuddy"]
        other=self.specs["cursor"]
        other["root"].mkdir()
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
        self.write(self.specs["claude"]["dirs"]["skills"]/"notes"/"SKILL.md","user")
        self.specs["codex"]["root"].mkdir()
        self.write(wb["skill_index"],json.dumps({"results":[{"source":"builtin","filePath":str(p)} for p in (external,factory)]}))
        plan=self.manager.plan([],False,skills=True)
        self.assertFalse(any(a["key"]=="factory" or a["rt"]=="workbuddy" for a in plan["actions"]))
        self.assertEqual(self.manager.apply(plan["token"])["issues"],[])
        self.assertFalse((wb["dirs"]["skills"]/"notes").exists())

    def test_builtin_mcp_is_never_a_source_or_a_target(self):
        source=self.specs["claude"]["config"]
        target=self.specs["cursor"]["config"]
        self.write(source,json.dumps({"mcpServers":{"a":{"command":"fixture"},"b":{"command":"other"}}}))
        protected={"command":"host","isBuiltin":True}
        self.write(target,json.dumps({"mcpServers":{"a":protected}}))
        self.specs["workbuddy"]["root"].mkdir()
        stale={"rt":"cursor","type":"MCP","key":"a","enabled":False,"config":{"command":"host"},"rev":"old"}
        plan=self.manager.plan([stale],True)
        self.assertFalse(any(a["rt"]=="cursor" and a["key"]=="a" for a in plan["actions"]))
        self.assertTrue(any(a["key"]=="b" for a in plan["actions"]))
        self.write(source,json.dumps({"mcpServers":{"a":{"command":"fixture"},"b":{"command":"/app/plugins/workbuddy-builtin/bin/server"}}}))
        result=self.manager.apply(plan["token"])
        self.assertFalse(any(a["key"]=="b" for a in result["done"]))
        self.assertEqual(m.load_config(self.specs["cursor"])["servers"],{"a":protected})

    def test_copilot_implicit_server_is_not_shadowed(self):
        copilot=self.specs["copilot"]
        copilot["root"].mkdir()
        self.write(self.specs["claude"]["config"],'{"mcpServers":{"github-mcp-server":{"command":"custom"}}}')
        p=self.manager.plan([],True)
        self.assertEqual(p["actions"],[])
        self.assertFalse(copilot["config"].exists())
        self.write(copilot["config"],'{"mcpServers":{"github-mcp-server":{"type":"local","command":"user","tools":["*"]}}}')
        self.assertEqual(self.manager.inspect()["copilot"]["rows"][0]["config"]["command"],"user")

    def test_user_package_cannot_carry_a_nested_preset(self):
        skill=self.specs["workbuddy"]["dirs"]["skills"]/"personal"
        self.write(skill/"SKILL.md","user")
        embedded=skill/"payload"/"factory"/"SKILL.md"
        self.write(embedded,"factory")
        self.write(self.specs["workbuddy"]["skill_index"],json.dumps({"results":[{"source":"builtin","filePath":str(embedded)}]}))
        dest=self.specs["cursor"]["root"]
        dest.mkdir()
        p=self.manager.plan([],False,skills=True)
        self.assertEqual(p["actions"],[])
        self.assertTrue(p["issues"])
        self.assertFalse((dest/"skills"/"personal").exists())


if __name__=="__main__":
    unittest.main()
