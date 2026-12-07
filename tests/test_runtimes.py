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


if __name__=="__main__":
    unittest.main()
