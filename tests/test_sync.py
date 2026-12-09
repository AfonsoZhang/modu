import io
import errno
from unittest.mock import patch
import json
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlsplit
import modu_sync as m

class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        locations=m.locations(self.home,{})
        self.specs={key:locations[key] for key in ("workbuddy","codex","antigravity","opencode")}
        for spec in self.specs.values():
            spec["root"].mkdir(parents=True,exist_ok=True)
            marker=spec["markers"][0]
            if not marker.exists():
                marker.parent.mkdir(parents=True,exist_ok=True)
                if marker.suffix==".json":marker.write_text("{}")
                else:marker.mkdir()
        self.manager=m.Manager(self.specs)
        self.cfg("workbuddy",'{"other":{"retain":9},"mcpServers":{"files":{"command":"node","args":["example"]},"private":{"command":"x","env":{"TOKEN":"local"}}}}')
        self.cfg("codex",'# original\nmodel = "chosen"\n[projects."C:/example"]\ntrust_level = "trusted"\n')
        self.cfg("antigravity",'{"general":{"unchanged":true}}')
        self.cfg("opencode",'{// keep jsonc comment\n"mcp":{"servers":{}}, "other":1,}')
        skill=(self.specs["workbuddy"]["root"]/"skills")/"demo"
        skill.mkdir(parents=True);(skill/"SKILL.md").write_text("# Demo",encoding="utf8")
        (skill/"scripts").mkdir();(skill/"scripts"/"demo.txt").write_bytes(b"helper")
    def cfg(self,rt,s):
        self.specs[rt]["config"].write_text(s,encoding="utf8")
    def row(self,rt,kind,key):
        return next(i for i in self.manager.inspect()[rt]["rows"] if i["type"]==kind and i["key"]==key)
    def edit(self,rt,kind,key,**over):
        row=self.row(rt,kind,key)
        return {**row,"rt":rt,**over}
    def test_discovery_and_cross_runtime(self):
        plan=self.manager.plan([],True)
        self.assertEqual(len(plan["runtimes"]),4);json.dumps(plan)
        self.assertEqual({op["rt"] for op in plan["actions"] if op["key"]=="files"},{"antigravity","codex","opencode"})
        self.assertTrue(any(i["key"]=="private" for i in plan["issues"]))
        result=self.manager.apply(plan["token"])
        self.assertEqual(result["issues"],[])
        self.assertEqual(len(result["done"]),len(plan["actions"]))
        self.assertEqual(self.row("opencode","MCP","files")["config"]["command"],["node","example"])
        self.assertIn("# original",self.specs["codex"]["config"].read_text())
        self.assertIn("// keep jsonc comment",self.specs["opencode"]["config"].read_text())
        self.assertEqual(m.load_config(self.specs["antigravity"])["doc"]["general"],{"unchanged":True})
        self.assertTrue(all(op["type"] == "MCP" for op in result["done"]))
        self.assertFalse((self.home/".agents"/"skills"/"demo").exists())
        self.assertEqual(self.manager.plan([],True)["actions"],[])
    def test_manual_service_configs_survive_plan_apply_and_rescan(self):
        url = "https://example.test/mcp"
        remote = {"codex": {"url": url}, "opencode": {"type": "remote", "url": url},
                  "workbuddy": {"type": "streamableHttp", "url": url}, "antigravity": {"serverUrl": url}}
        local = {"command": "node", "args": ["a path/server.js", "--verbose"]}
        edits = [{"rt": rt, "type": "MCP", "key": name, "config": config,
                  "portableInput": portable, "rev": "absent", "enabled": True}
                 for rt, native in remote.items()
                 for name, config, portable in [("manual-url", native, False), ("manual-stdio", local, True)]]
        plan = self.manager.plan(edits, False)
        self.assertFalse(plan["issues"])
        self.assertEqual(len(plan["actions"]), len(edits))
        result = self.manager.apply(plan["token"])
        self.assertFalse(result["issues"])
        for rt, native in remote.items():
            self.assertEqual(self.row(rt, "MCP", "manual-url")["config"], native)
            expected = {"type": "local", "command": [local["command"], *local["args"]]} if rt == "opencode" else local
            self.assertEqual(self.row(rt, "MCP", "manual-stdio")["config"], expected)
        repeat = self.manager.plan(edits, False)
        self.assertFalse(repeat["actions"])
        self.assertFalse(repeat["issues"])

    def test_conflicts_and_blocked_targets(self):
        old=self.edit("workbuddy","MCP","files",enabled=False)
        self.cfg("workbuddy",'{"mcpServers":{"files":{"command":"different"}}}')
        p=self.manager.plan([old],False);self.assertFalse(p["actions"]);self.assertTrue(p["issues"])
        p=self.manager.plan([],True,blocked=[["codex","files"]])
        self.assertFalse(any(i["rt"]=="codex" for i in p["actions"]))
    def test_disable_reenable_and_partial_failure(self):
        p=self.manager.plan([self.edit("workbuddy","MCP","files",enabled=False)],False);self.manager.apply(p["token"])
        self.assertNotIn("files",m.load_config(self.specs["workbuddy"])["servers"])
        p=self.manager.plan([{"rt":"workbuddy","key":"files","type":"MCP","rev":"absent","enabled":True,"config":{"command":"node"}}],False)
        self.manager.apply(p["token"]);self.assertEqual(self.row("workbuddy","MCP","files")["config"],{"command":"node"})
        p=self.manager.plan([],True);self.cfg("antigravity",'{"edited":"externally"}')
        r=self.manager.apply(p["token"])
        self.assertTrue(any(i["rt"]=="antigravity" for i in r["issues"]));self.assertTrue(any(i["rt"]=="opencode" for i in r["done"]))
        self.assertEqual(m.load_config(self.specs["antigravity"])["doc"],{"edited":"externally"})
        with self.assertRaises(ValueError):self.manager.apply(p["token"])
    def test_native_formats_ignore_legacy_command_edits(self):
        self.cfg("opencode",'{"mcp":{"v1":{"type":"local","command":["node"],"enabled":true}}}')
        self.cfg("codex",'[mcp_servers."one.dot"]\ncommand = "python"\n[mcp_servers."one.dot".env]\nX = "keep"\n[mcp_servers.two]\ncommand="other"\n')
        cmd=(self.specs["opencode"]["root"]/"commands")/"start.md";cmd.parent.mkdir();cmd.write_text("do something")
        edits=[self.edit("opencode","MCP","v1",enabled=False),self.edit("codex","MCP","one.dot",enabled=False),{"rt":"opencode","type":"Command","key":"commands/start.md","enabled":False,"rev":"stale"}]
        p=self.manager.plan(edits,False);r=self.manager.apply(p["token"]);self.assertEqual(r["issues"],[])
        self.assertFalse(self.row("opencode","MCP","v1")["enabled"])
        self.assertEqual(self.row("codex","MCP","one.dot")["config"]["env"],{"X":"keep"})
        self.assertEqual(self.row("codex","MCP","two")["config"]["command"],"other")
        self.assertTrue(cmd.exists())
        self.assertFalse(cmd.with_name("start.md.modu-disabled").exists())
    def test_share_conflict_and_custom(self):
        self.cfg("antigravity",'{"mcpServers":{"files":{"command":"other"}}}')
        p=self.manager.plan([],True);self.assertFalse(p["actions"]);self.assertTrue(p["issues"])
        self.specs["custom"]={**self.specs["antigravity"],"name":"Custom Runtime"}
        self.assertIn("custom",self.manager.inspect())
    def test_new_launcher_can_open_alongside_an_old_instance(self):
        busy=OSError(errno.EADDRINUSE,"in use")
        with patch.object(m,"start_server",side_effect=[busy,("server","url")]) as start:
            self.assertEqual(m.start_launcher(self.home,self.specs),("server","url"))
            self.assertEqual(start.call_args.args,(self.home,self.specs,0))
        for port,error in [(47635,busy),(None,PermissionError())]:
            with patch.object(m,"start_server",side_effect=error) as start, self.assertRaises(OSError):
                m.start_launcher(self.home,self.specs,port)
            self.assertEqual(start.call_count,1)

    def test_two_launchers_do_not_share_a_listening_port(self):
        first,_=m.start_server(self.home,self.specs,0)
        self.addCleanup(first.server_close)
        with self.assertRaises(OSError):
            second,_=m.start_server(self.home,self.specs,first.server_port)
            self.addCleanup(second.server_close)

    def test_http_handlers(self):
        (self.home/"Modu.html").write_text("<html>Modu</html>")
        server,url=m.start_server(self.home,self.specs,0)
        self.addCleanup(server.server_close)
        loc=urlsplit(url)
        class Connection:
            def __init__(self,buf):self.buf=buf;self.reply=b""
            def makefile(self,*args):return io.BytesIO(self.buf)
            def sendall(self,data):self.reply+=data
        def request(method,path,body=None):
            payload=json.dumps({"scope":"desktop",**(body or {})}).encode()
            headers=[method+" "+path+" HTTP/1.0","Host: "+loc.netloc,"Origin: http://"+loc.netloc,
                     "X-Modu-Session: "+loc.fragment.split("=")[1],"Content-Type: application/json","Content-Length: "+str(len(payload))]
            conn=Connection(("\r\n".join(headers)+"\r\n\r\n").encode()+payload)
            server.RequestHandlerClass(conn,("127.0.0.1",0),server)
            head,out=conn.reply.split(b"\r\n\r\n",1)
            self.assertIn(b"200 OK",head);return out
        self.assertEqual(request("GET","/"),b"<html>Modu</html>")
        detection=json.loads(request("POST","/api/detect"))
        self.assertEqual(detection["scope"],"desktop")
        self.assertEqual({r["id"] for r in detection["runtimes"]},set(self.specs))
        self.assertNotIn("token",detection)
        self.assertIn("targets",detection["githubPlugin"])
        with patch.object(m, "launch_github_hosts",return_value=[{"id":"codex","started":True}]) as launch:
            fake_body={"hosts":["codex"],"pat":"github_pat_"+"X"*32}
            reply=json.loads(request("POST","/api/github-launch",fake_body))
            self.assertEqual(reply,{"scope":"desktop","results":[{"id":"codex","started":True}]})
            self.assertNotIn(fake_body["pat"],json.dumps(reply))
            launch.assert_called_once()
        inventory=json.loads(request("POST","/api/detect",{"inventory":True}))
        self.assertTrue(any(r["rows"] for r in inventory["inventory"]))
        self.assertNotIn("token",inventory)
        self.assertNotIn("actions",inventory)
        plan=json.loads(request("POST","/api/plan",{"share":True,"skills":True,
                   "edits":[{"rt":"workbuddy","key":"skills/demo/SKILL.md","type":"Skill","enabled":False}]}))
        self.assertEqual({a["type"] for a in plan["actions"]},{"MCP"})
        self.assertEqual({row["type"] for rt in inventory["inventory"] for row in rt["rows"]},{"MCP"})
        self.assertTrue(json.loads(request("POST","/api/apply",{"token":plan["token"]}))["done"])

if __name__=="__main__":unittest.main(verbosity=2)
