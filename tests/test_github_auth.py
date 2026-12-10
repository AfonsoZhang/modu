import io
import json
from email.message import Message
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import modu_sync as m


class Reply(io.BytesIO):
    def __init__(self, status, body=b"", kind="application/json", session=None):
        super().__init__(body)
        self.status=status
        self.headers=Message()
        self.headers["Content-Type"]=kind
        if session:self.headers["Mcp-Session-Id"]=session

    def getheader(self,key,default=""):
        return self.headers.get(key,default)


class SharedGithubTests(TestCase):
    def setUp(self):
        self.secret="github_pat_"+"x"*32
        self.record=None
        self.requests=[]
        self.reject=False
        case=self

        class Endpoint:
            def __init__(self,host,timeout):
                self.host=host
                case.assertIn(host,("api.github.com","api.githubcopilot.com"))

            def request(self,verb,path,body=None,headers=None):
                case.assertEqual(headers["Authorization"],"Bearer "+case.secret)
                case.assertNotIn(case.secret,str(body))
                msg=json.loads(body) if body else {}
                case.requests.append((self.host,verb,path,dict(headers),msg))
                if self.host=="api.github.com":
                    case.assertEqual((verb,path),("GET","/user"))
                    self.reply=Reply(200,b'{"login":"octo"}')
                    return
                case.assertEqual(path,"/mcp/")
                if verb=="DELETE":
                    self.reply=Reply(204);return
                if case.reject:
                    self.reply=Reply(403);return
                if msg["method"]=="notifications/initialized":
                    self.reply=Reply(202);return
                result={"tools":[]} if msg["method"]=="tools/list" else {"protocolVersion":"2025-11-25"}
                frame=json.dumps({"jsonrpc":"2.0","id":msg["id"],"result":result}).encode()
                if msg["method"]=="tools/list":
                    case.assertEqual(headers["Mcp-Session-Id"],"test-session")
                    case.assertEqual(headers["MCP-Protocol-Version"],"2025-11-25")
                    self.reply=Reply(200,b":keepalive\n\nevent: message\ndata: "+frame+b"\n\n","text/event-stream")
                else:
                    self.reply=Reply(200,frame,session="test-session")

            def getresponse(self):
                return self.reply

            def close(self):
                pass

        def vault(action,entry=None):
            if action=="store":self.record=entry.copy()
            if action=="erase":self.record=None
            return self.record
        for mock in (patch.object(m.http.client,"HTTPSConnection",Endpoint),patch.object(m,"vault_github",side_effect=vault),
                     patch.object(m,"shared_program",return_value="/test/tool")):
            mock.start();self.addCleanup(mock.stop)

    def test_verify_before_saving_and_disconnect(self):
        status=m.authorize_github({"mode":"pat","pat":self.secret,"url":"https://unrelated.invalid"})
        self.assertEqual(status["login"],"octo")
        self.assertNotIn(self.secret,json.dumps(status))
        self.assertEqual([r[4].get("method") for r in self.requests],[None,"initialize","notifications/initialized","tools/list",None])
        self.assertEqual(self.record["pat"],self.secret)
        before=self.record.copy()
        self.reject=True
        with self.assertRaisesRegex(ValueError,"拒绝访问"):
            m.authorize_github({"mode":"pat","pat":self.secret})
        self.assertEqual(self.record,before)
        self.assertFalse(m.authorize_github({"mode":"disconnect"})["login"])
        self.assertIsNone(self.record)

    def test_named_account_stdio_and_no_token_in_host_io(self):
        with patch.object(m,"shared_gh_token",return_value=self.secret) as token:
            status=m.authorize_github({"mode":"gh"})
            self.assertEqual(status["mode"],"gh")
            self.assertNotIn(self.secret,json.dumps(self.record))
            self.requests.clear()
            messages=[{"jsonrpc":"2.0","method":"initialize","id":1,"params":{}},
                      {"jsonrpc":"2.0","method":"notifications/initialized"},
                      {"jsonrpc":"2.0","method":"tools/list","id":2}]
            stdin=io.BytesIO(b"\n".join(json.dumps(msg).encode() for msg in messages)+b"\n")
            stdout=io.BytesIO()
            with (patch.object(m.sys,"stdin",SimpleNamespace(buffer=stdin)),
                  patch.object(m.sys,"stdout",SimpleNamespace(buffer=stdout))):
                self.assertEqual(m.run_shared_github(),0)
            token.assert_called_with("octo")
            frames=[json.loads(s) for s in stdout.getvalue().splitlines()]
            self.assertEqual([r["id"] for r in frames],[1,2])
            self.assertEqual(frames[1]["result"],{"tools":[]})
            self.assertNotIn(self.secret.encode(),stdout.getvalue())

    def test_revocation_stops_existing_process(self):
        record={"login":"octo","mode":"pat","pat":self.secret,"revision":"old"}
        stdin=io.BytesIO(b'{"jsonrpc":"2.0","id":5,"method":"tools/list"}\n')
        stdout=io.BytesIO()
        with (patch.object(m,"vault_github",side_effect=[record,None]),
              patch.object(m.sys,"stdin",SimpleNamespace(buffer=stdin)),
              patch.object(m.sys,"stdout",SimpleNamespace(buffer=stdout))):
            m.run_shared_github()
        self.assertIn("error",json.loads(stdout.getvalue()))
        self.assertFalse(self.requests)
