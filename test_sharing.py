import base64
import http.client
import json
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
from unittest import TestCase, mock, skipUnless

import connections
import handoff
import hub
import local_hub


class Sharing(TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.server=hub.make_server(self.root)
        self.addCleanup(self.server.server_close)
        self.server.workspace=local_hub.prepare(self.root/"vault",hub.ROOT)
        self.state=self.server.workspace
        self.group=dict(name="DataStage / test",items=[dict(type="ChatGPT",title="GPT",text="x",
            goal="목표",decisions=["결정"],rejected=["기각"],todo=["검증"])],memo="공동 업무",handoff=True)

    def payload(self):
        data=dict(groups=[dict(name="미분류",items=[]),self.group],repos=[])
        return json.dumps(dict(data=data,revision=local_hub.state(self.state)["revision"],
                               plans={"1":[dict(path="x.py",status="분기 확인",current=None)]})).encode()

    def test_repo_links_survive_new_app_and_missing_paths(self):
        stored=self.root/"settings.json"
        old=self.root/"workspace_hub-main"
        old.mkdir()
        with mock.patch("connections.settings_file",return_value=stored),mock.patch.dict("os.environ",{},clear=True):
            connections.configure(self.server,dict(workspace=str(self.state),project=str(old),vault=str(old),
                url="https://demo.invalid/v1",model="demo",autoAnalysis=True),hub.ROOT)
            hub.public_repos(self.server,"owner/demo@main",True)
            rev=hub.repo_settings(self.server)["revision"]
            rows=[dict(repo="owner/demo",who="팀 저장소",branch="main",person="team",folder="test",token="hidden",files=[["f.sql","hash"]])]
            raw=json.dumps(dict(revision=rev,items=rows)).encode()
            hub.repo_settings(self.server,raw)
            with self.assertRaises(hub.ReaderError):
                hub.repo_settings(self.server,raw)
            old.rmdir()
            with hub.make_server(self.root) as new:
                connections.restore(new,hub.ROOT)
                self.assertEqual(new.workspace,self.state)
                self.assertTrue(new.path_warning)
                self.assertIsNone(new.vault)
                self.assertTrue(new.auto_analysis)
                self.assertEqual(hub.public_repos(new),["owner/demo@main"])
                result=hub.repo_settings(new)
                self.assertNotIn("hidden",json.dumps(result))
                self.assertEqual(result["items"][0]["person"],"team")
                self.assertEqual(result["items"][0]["files"],[["f.sql","hash"]])
                self.assertIsNone(local_hub.state(new.workspace)["data"])

    def test_public_snapshots(self):
        import io
        import zipfile
        import updater
        data=io.BytesIO()
        with zipfile.ZipFile(data,"w") as archive:
            archive.writestr("demo-main/paging.py","example")
            archive.writestr("demo-main/.agent/review.json",'{"title":"paging","request":"sample"}')
        snap=hub.repo_snapshot(data.getvalue())
        self.assertIn("paging.py",snap["files"])
        self.assertEqual(snap["reviews"][0]["title"],"paging")
        self.assertEqual(hub.public_repos(self.server),[])
        self.assertEqual(hub.public_repos(self.server,"user/demo@main",True),["user/demo@main"])
        self.assertEqual(hub.public_repos(self.server,"user/demo@main",False),[])
        for repo,branch in [("bad/../x","ok"),("valid/name","../main"),("good/demo","a?b"),("good/demo","a#b")]:
            with self.assertRaises(ValueError):
                updater.repo_url(repo,branch)
        with mock.patch("updater.windows_download",return_value=data.getvalue()) as win:
            updater.repo_download("user/demo","work/test",True)
            win.assert_called_once_with("https://codeload.github.com/user/demo/zip/refs/heads/work/test")

    def test_ip_limits(self):
        values=dict(ip="100.64.1.5",port="8443")
        for peers in ("0.0.0.0/0", "0.0.0.0", "10.1.2.3/24", "100.64.1.5", "127.0.0.1"):
            with self.assertRaises(connections.TeamError):
                connections.endpoint(dict(values,peers=peers))
        addr,peers=connections.endpoint(dict(values,peers="10.1.2.3, 10.1.2.4"))
        self.assertEqual(set(map(str,peers)),{"10.1.2.3/32","10.1.2.4/32"})
        _,nets=connections.endpoint(values)
        self.assertEqual(list(map(str,nets)),["100.64.1.0/24"])
        self.assertTrue(connections.Shared.verify_request(mock.Mock(peers=nets),None,("100.64.1.99",1)))
        self.assertFalse(connections.Shared.verify_request(mock.Mock(peers=nets),None,("100.64.2.99",1)))
        with self.assertRaises(connections.TeamError):
            connections.endpoint(dict(values,ip="0.0.0.0",peers="10.1.2.3"))

    def test_connection_probe(self):
        real=connections.Probe
        with mock.patch("connections.Probe",side_effect=lambda addr,handler:real(("127.0.0.1",0),handler)):
            url=connections.probe(self.server,dict(ip="10.0.0.1",port=8443,peers="10.0.0.2"))["url"]
        p=self.server.probe
        self.addCleanup(connections.stop_probe,self.server)
        self.assertTrue(url.endswith(p.route))
        self.assertFalse(p.verify_request(None,("10.0.0.3",5000)))
        self.assertTrue(p.verify_request(None,("10.0.0.2",5000)))
        p.peers={connections.ipaddress.IPv4Network("127.0.0.1/32")}
        def get(path):
            client=http.client.HTTPConnection("127.0.0.1",p.server_port,timeout=2)
            client.request("GET",path,headers={"Host":p.host})
            r=client.getresponse()
            data=r.read()
            client.close()
            return r.status,data
        for path in ["/","/state","/reader.js","/desktop-sessions"]:
            self.assertEqual(get(path)[0],404)
        self.assertIn("연결 성공".encode(),get(p.route)[1])
        self.assertIsNone(self.server.team)
        connections.stop_probe(self.server,p)
        self.assertIsNone(self.server.probe)

    def test_http_team(self):
        values=dict(ip="10.0.0.20",port=8443,protocol="http")
        info=connections.team(self.server,dict(values,preview=True),hub.Handler)
        self.assertEqual(info,dict(team="http://10.0.0.20:8443",scope="10.0.0.0/24"))
        self.assertIsNone(self.server.team)
        for bad in (values,dict(values,protocol="ftp"),dict(values,minutes=-1,acknowledge=True)):
            with self.assertRaises(connections.TeamError):
                connections.team(self.server,bad,hub.Handler)
        local_hub.state(self.state,self.payload())
        real=connections.Shared
        def start(minutes):
            with mock.patch("connections.Shared",side_effect=lambda addr,h:real(("127.0.0.1",0),h)):
                return connections.team(self.server,dict(values,acknowledge=True,minutes=minutes),hub.Handler)
        reply=start(30)
        self.addCleanup(connections.stop_team,self.server)
        t=self.server.team
        self.assertIsNone(t.tls)
        self.assertEqual(t.timer.interval,1800)
        self.assertEqual(connections.settings(self.server)["teamUntil"],reply["until"])
        self.assertTrue(t.verify_request(None,("10.0.0.21",1)))
        self.assertFalse(t.verify_request(None,("10.0.1.21",1)))
        t.peers={connections.ipaddress.IPv4Network("127.0.0.1/32")}
        def request(path,body=b"",origin=t.origin):
            client=http.client.HTTPConnection("127.0.0.1",t.server_port,timeout=3)
            headers={"Host":t.host,"Origin":origin,"X-Hub-Key":t.key}
            client.request("GET" if path in ["/","/reader.js"] else "POST",path,body,headers)
            r=client.getresponse()
            data=r.read()
            client.close()
            return r.status,data
        self.assertNotIn("password",reply)
        self.assertIsNone(t.password)
        self.assertEqual(request("/")[0],200)
        self.assertIn(b"window.teamView=true",request("/reader.js")[1])
        self.assertEqual(request("/state",origin="http://unrelated.invalid")[0],403)
        for route in ("/team","/settings","/desktop-sessions","/auto-analysis","/notes","/analyze","/update"):
            self.assertEqual(request(route)[0],403)
        self.group["memo"]="공유 테스트"
        self.assertEqual(request("/state",self.payload())[0],200)
        self.assertEqual(json.loads(request("/state")[1])["data"]["groups"][1]["memo"],"공유 테스트")
        t.until=1
        self.assertEqual(request("/state")[0],403)
        t.timer.function(*t.timer.args)
        self.assertIsNone(self.server.team)
        new=start(0)
        self.assertNotIn("password",new)
        self.assertEqual(new["until"],0)
        connections.stop_team(self.server,t)
        self.assertIsNotNone(self.server.team)
        connections.team(self.server,{"stop":True},hub.Handler)
        self.assertIsNone(self.server.team)

    def test_update_team_resume(self):
        real=connections.Shared
        with mock.patch("connections.Shared",side_effect=lambda addr,h:real(("127.0.0.1",0),h)):
            old=connections.team(self.server,dict(ip="10.0.0.20",port=8443,protocol="http",minutes=30,acknowledge=True),hub.Handler)
            snapshot=connections.capture_team(self.server)
            self.addCleanup(connections.stop_team,self.server)
            connections.stop_team(self.server)
            self.assertTrue(connections.resume_team(self.server,snapshot,hub.Handler))
            t=self.server.team
            self.assertEqual(t.origin,old["team"])
            self.assertEqual(t.until,old["until"])
            self.assertEqual(t.key,snapshot["key"])
            self.assertEqual(t.peers,{connections.ipaddress.IPv4Network("10.0.0.0/24")})
            connections.stop_team(self.server)
            self.assertFalse(connections.resume_team(self.server,dict(snapshot,until=1),hub.Handler))
            self.assertIsNone(self.server.team)

    def test_memory(self):
        result=local_hub.state(self.state,self.payload())
        folder=Path(result["handoffs"]["1"]["path"])
        for name in handoff.NAMES:
            self.assertTrue((folder/name).is_file())
        self.assertIn("분기 확인",(folder/"context.md").read_text("utf8"))
        self.assertIn("기각",(folder/"decisions.md").read_text("utf8"))
        self.assertFalse(local_hub.files(self.state))
        self.group["memo"]="바꾼 내용"
        local_hub.state(self.state,self.payload(),True)
        self.assertIn("바꾼 내용",(folder/"context.md").read_text("utf8"))
        (folder/"AGENTS.md").write_text("custom")
        self.assertIn("error",local_hub.state(self.state,self.payload())["handoffs"]["1"])
        self.assertEqual((folder/"AGENTS.md").read_text(),"custom")

    @mock.patch("key_store.AVAILABLE",False)
    def test_settings(self):
        settings=self.root/"settings.json"
        values=dict(workspace=str(self.state),project=str(self.root),vault=str(self.root),
                    url="https://internal.example/v1/chat/completions",model="demo",token="private-test-key")
        with mock.patch("connections.settings_file",return_value=settings):
            values.update(gptProject=" Example ",localAnalysis="on")
            reply=connections.configure(self.server,values,hub.ROOT)
            self.assertEqual(reply["gptProject"],"Example")
            self.assertTrue(reply["localAnalysis"])
            self.assertEqual(json.loads(settings.read_text())["gptProject"],"Example")
            self.assertNotIn("private-test-key",settings.read_text()+json.dumps(reply))
            values.update(url="https://other.example/v1/chat/completions",token="")
            self.assertFalse(connections.configure(self.server,values,hub.ROOT)["hasKey"])
            values.update(url="http://external.example/")
            with self.assertRaises(ValueError):
                connections.configure(self.server,values,hub.ROOT)

    @skipUnless(shutil.which("openssl"),"openssl required for isolated test")
    def test_shared_listener(self):
        cert,key=self.root/"cert.pem",self.root/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
            "-subj","/CN=localhost","-addext","subjectAltName=IP:127.0.0.1",
            "-keyout",str(key),"-out",str(cert)],capture_output=True,check=True)
        shared=connections.Shared
        with mock.patch("connections.Shared",side_effect=lambda addr,handler:shared(("127.0.0.1",0),handler)):
            info=connections.team(self.server,dict(ip="100.64.1.5",peers="10.0.0.2",port=8443,cert=str(cert),key=str(key)),hub.Handler)
        self.addCleanup(connections.team,self.server,{"stop":True},hub.Handler)
        t=self.server.team
        self.assertFalse(t.verify_request(None,("10.0.0.3",1234)))
        self.assertTrue(t.verify_request(None,("10.0.0.2",1234)))
        snapshot=connections.capture_team(self.server)
        connections.stop_team(self.server)
        with mock.patch("connections.Shared",side_effect=lambda addr,h:shared(("127.0.0.1",0),h)):
            self.assertTrue(connections.resume_team(self.server,snapshot,hub.Handler))
        t=self.server.team
        self.assertEqual(t.password,info["password"])
        self.assertEqual(t.key,snapshot["key"])
        self.assertEqual(t.peers,{connections.ipaddress.IPv4Network("10.0.0.2/32")})
        t.peers={connections.ipaddress.IPv4Network("127.0.0.1/32")}
        def call(url,auth=True,body=b""):
            conn=http.client.HTTPSConnection("127.0.0.1",t.server_port,timeout=4,context=ssl.create_default_context(cafile=str(cert)))
            headers={"Host":t.host,"Origin":t.origin,"X-Hub-Key":t.key}
            if auth:
                headers["Authorization"]="Basic "+base64.b64encode(("team:"+info["password"]).encode()).decode()
            conn.request("GET" if url in ("/","/reader.js") else "POST",url,body,headers)
            response=conn.getresponse()
            data=response.read()
            conn.close()
            return response.status,data
        self.assertEqual(call("/",False)[0],401)
        self.assertIn(b"window.teamView=true",call("/reader.js")[1])
        self.assertEqual(call("/")[0],200)
        for url in ["/update","/check-github","/settings","/team","/notes","/probe","/public-repos","/auto-analysis","/desktop-sessions","/desktop-conversation","/flow","/conversation","/sessions","/analyze"]:
            self.assertEqual(call(url)[0],403)
        local_hub.state(self.state,self.payload())
        self.group["memo"]="second"
        body=self.payload()
        self.assertEqual(call("/state",body=body)[0],200)
        self.assertTrue(json.loads(call("/state",body=body)[1])["conflict"])
        self.assertEqual(json.loads(call("/state")[1])["data"]["groups"][1]["memo"],"second")
        self.assertEqual(json.loads(call("/local")[1])["files"],[])
