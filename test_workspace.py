import json
from io import BytesIO
from zipfile import ZipFile
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase, mock, skipUnless
import importlib.util
import os
import hub
import notes
import local_hub


class WorkspaceTests(TestCase):
    def test_work_progress_without_project(self):
        fields=dict(part="입력 검증", goal="누락 확인", completed="파일 확인", in_progress="빈 값 검사")
        summary=local_hub._summary(json.dumps(fields),[])
        for k, v in fields.items():
            self.assertEqual(summary[k],v)
        self.assertFalse(summary["confident"])

    def test_note(self):
        data = notes.parse("2026-12-24.md", "## DataStage\n- [ ] 내일까지 테스트\n## 공통코드\n- [x] 완료\n모레 검토 필요\n![[Pasted image.png]]")
        self.assertEqual(data["sections"][0]["tasks"][0]["due"], "2026-12-25")
        self.assertEqual(data["sections"][1]["tasks"][0]["due"], "2026-12-26")
        self.assertEqual(len(data["sections"]), 2)
        for name in ["2026-12-24/기타.md", "2026-02-30.md", "참고.md"]:
            self.assertIsNone(notes.parse(name, "내일까지 작성")["sections"][0]["tasks"][0]["due"])

    def test_vault(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            (root / "_attachments").mkdir()
            (root / "_attachments" / "test.md").touch()
            (root / "_attachments" / "image.png").touch()
            (root / "기타.md").write_text("![[image.png]]",encoding="utf8")
            result=notes.scan(root)["notes"]
            self.assertEqual(len(result),1)
            self.assertEqual(result[0]["images"],["_attachments/image.png"])

    def test_git_zip(self):
        for comment in [b"", b"a"*40]:
            buf=BytesIO()
            with ZipFile(buf,"w") as z:
                z.writestr("demo-main/a.py","abc")
                z.writestr("demo-main/.agent/review.json",json.dumps({"sha256":{"a.py":"wrong"}}))
                z.comment=comment
            self.assertEqual(notes.snapshot(buf.getvalue())["commit"],comment.decode())
            self.assertEqual(notes.review_zip(buf.getvalue())[0]["zip_checks"]["a.py"],"mismatch")

    def test_edit_evidence(self):
        tool={"type":"tool","tool":"write","state":{"status":"completed","time":{"end":120},
              "input":{"filePath":"/src/a.py","content":"hello"}}}
        data={"info":{"directory":"/src"},"messages":[{"info":{"role":"assistant"},"parts":[tool]}]}
        edit=hub.transcript(data)[0]["edits"][0]
        self.assertEqual((edit["path"],edit["modified_at"]),("a.py",120))
        self.assertNotIn("content",edit)
        tool["state"]["status"]="error"
        self.assertFalse(hub.changes([tool]))

    def test_local(self):
        with TemporaryDirectory() as d:
            base=Path(d)
            app=base/"app"
            with self.assertRaises(ValueError):
                local_hub.prepare(app/"files",app)
            root=local_hub.prepare(base/"vault",app)
            (root/"Documents"/"test.docx").touch()
            (root/"DataStage"/"demo.json").write_text('{"nodes":[]}')
            self.assertEqual(len(local_hub.files(root)),2)
            self.assertEqual(local_hub.flow(root,"DataStage/demo.json"),{"nodes":[]})
            with self.assertRaises(ValueError):
                local_hub.flow(root,"Documents/test.docx")

    @skipUnless(importlib.util.find_spec("httpx"), "Optional httpx")
    def test_gateway(self):
        with mock.patch.dict(os.environ,{"HUB_LLM_URL":"https://example.invalid/v1/chat/completions",
                                        "HUB_LLM_MODEL":"internal-demo"},clear=True):
            with mock.patch("httpx.Client") as client:
                post=client.return_value.__enter__.return_value.post
                post.return_value.json.return_value={"choices":[{"message":{"content":"result"}}]}
                for mode in ["context","flow","classify"]:
                    self.assertEqual(local_hub.ask(mode,"preview")["answer"],"result")
                    self.assertEqual(post.call_args.kwargs["json"]["messages"][1]["content"],"preview")

    def test_gateway_paths_and_http_error(self):
        from types import SimpleNamespace
        for suffix in ("v1","v1/","v1/chat/completions"):
            self.assertEqual(local_hub.chat_url("https://demo.invalid/internal/"+suffix),"https://demo.invalid/internal/v1/chat/completions")
        self.assertEqual(local_hub.chat_url("https://demo.invalid/custom"),"https://demo.invalid/custom")
        cause=SimpleNamespace(response=SimpleNamespace(status_code=404,text="model_not_found private-data"))
        self.assertIn("모델 ID",local_hub.gateway_error(cause))
        self.assertNotIn("private-data",local_hub.gateway_error(cause))
        cause.response.text="not found"
        self.assertIn("경로",local_hub.gateway_error(cause))

    @skipUnless(importlib.util.find_spec("httpx"),"Optional httpx")
    def test_v1_saved_gateway(self):
        config=dict(url="https://gateway.invalid/v1",model="demo",ca="",token="test-only")
        with mock.patch("httpx.Client") as client:
            post=client.return_value.__enter__.return_value.post
            post.return_value.json.return_value={"choices":[{"message":{"content":"OK"}}]}
            for kind in ("test","team_code","work_summary","commit_summary","session_summary","person_summary"):
                local_hub.ask(kind,"test",config)
                self.assertEqual(post.call_args.args[0],"https://gateway.invalid/v1/chat/completions")
                self.assertEqual(post.call_args.kwargs["headers"]["Authorization"],"Bearer test-only")
                self.assertEqual(config["url"],"https://gateway.invalid/v1")

    def test_saved_groups(self):
        with TemporaryDirectory() as d:
            root=local_hub.prepare(Path(d)/'local',Path(d)/'app')
            first=local_hub.state(root)
            data=dict(groups=[dict(name="테스트",items=[])],repos=[])
            raw=json.dumps(dict(revision=first['revision'],data=data)).encode()
            local_hub.state(root,raw)
            self.assertEqual(local_hub.state(root)['data'],data)
            self.assertTrue(local_hub.state(root,raw)['conflict'])
            self.assertEqual(local_hub.files(root),[])
    def test_first_analysis_then_delta(self):
        import connections
        import time
        with TemporaryDirectory() as d, hub.make_server(Path(d)) as server:
            server.workspace=local_hub.prepare(Path(d)/"vault",Path(d)/"app")
            server.config.update(url="https://internal.example/chat/completions",model="demo")
            ids=[f"ses_{i}" for i in range(47)]
            server.desktop_ids=set(ids)
            calls=[]
            transcripts={sid:[dict(role="user",text="original "+sid)] for sid in ids}
            def gateway(kind,payload,config):
                calls.append(json.loads(payload))
                return {"answer":json.dumps(dict(area="DataStage",topic="페이징",confident=True,goal="분할"))}
            def run(restore=False):
                req=dict(kind="session_summary",entries=[dict(name="제목",id=i) for i in ids],
                         areas=["DataStage"],restore=restore)
                status=hub.analysis_request(server,req)
                deadline=time.monotonic()+6
                while not status["done"]:
                    self.assertLess(time.monotonic(),deadline)
                    time.sleep(.01)
                    status=hub.analysis_request(server,{"job":status["job"]})
                return status
            with mock.patch("hub.desktop_sessions",side_effect=lambda sid:transcripts[sid]),mock.patch("local_hub.ask",side_effect=gateway):
                with self.assertRaises(hub.ReaderError):
                    run()
                server.auto_analysis=True
                self.assertTrue(connections.settings(server)["firstAnalysis"])
                self.assertEqual(run()["processed"],47)
                self.assertFalse(connections.settings(server)["firstAnalysis"])
                self.assertEqual(len(calls),47)
                self.assertEqual(run()["cached"],47)
                self.assertEqual(len(calls),47)
                transcripts[ids[0]].append(dict(role="assistant",text="new answer"))
                ids.append("ses_new")
                server.desktop_ids.add("ses_new")
                transcripts["ses_new"]=[dict(role="user",text="new task")]
                self.assertEqual(run(True)["waiting"],2)
                self.assertEqual(len(calls),47)
                status=run()
                self.assertEqual(status["cached"],46)
                self.assertEqual(len(calls),49)
                self.assertIn("new answer",str(calls[-2]["records"]))
                self.assertNotIn("original",str(calls[-2]["records"]))
                self.assertTrue(calls[-2]["previous"])
                self.assertIn("new task",str(calls[-1]["records"]))
                self.assertFalse(local_hub.files(server.workspace))
                self.assertFalse(any("original" in p.read_text() for p in (server.workspace/".hub-analysis").iterdir()))

    def test_long_analysis_recovery(self):
        import threading
        with TemporaryDirectory() as d:
            config=dict(url="https://example.invalid",model="model")
            req=(Path(d),config,"session_summary","ses_0",list(local_hub._segments([
                dict(role="user",text="start"+"x"*17000+"end")])),dict(areas=["DataStage"]),
                threading.Event(),lambda *a:None)
            result=dict(answer=json.dumps(dict(goal="goal",confident=True,area="DataStage",topic="paging")))
            with mock.patch("local_hub.ask",side_effect=[result,dict(answer="oops")]) as ask:
                with self.assertRaises(local_hub.InvalidSummary):
                    local_hub.analyze_cached(*req)
                self.assertEqual(ask.call_count,2)
            with mock.patch("local_hub.ask",return_value=result) as ask:
                self.assertTrue(local_hub.analyze_cached(*req)[0]["confident"])
                self.assertEqual(ask.call_count,1)
                sent=ask.call_args.args[1]
                self.assertIn("end",sent)
                self.assertNotIn("start",sent)
                self.assertTrue(local_hub.analyze_cached(*req)[1])
                self.assertEqual(ask.call_count,1)
            self.assertFalse(local_hub._summary(result["answer"],["공통코드"])["confident"])

    def test_person_summary_cache_and_isolation(self):
        with TemporaryDirectory() as d, hub.make_server(Path(d)) as server:
            server.workspace=Path(d)
            server.config.update(url="https://internal.example/v1/chat/completions",model="test")
            def run(name,text):
                job=hub.AnalysisJob(server,dict(kind="person_summary",entries=[dict(name=name,content=[text])]))
                job.run()
                self.assertEqual(job.failures,0)
                return job.cached
            with mock.patch("local_hub.ask",return_value={"answer":"이전 요약"}) as ask:
                self.assertEqual(run("운영자","본인 메모"),0)
                self.assertEqual(run("운영자","본인 메모"),1)
                self.assertEqual(run("팀원","코드 변경"),0)
                self.assertNotIn("본인 메모",ask.call_args.args[1])
                self.assertEqual(run("운영자","새 작업"),0)
                self.assertIsNone(json.loads(ask.call_args.args[1])["previous"])
                self.assertEqual(ask.call_count,3)

    def test_group_cache(self):
        import threading
        with TemporaryDirectory() as d:
            def analyze(parts):
                return local_hub.analyze_cached(Path(d),dict(url="https://example.invalid",model="m"),
                    "work_summary","DataStage / paging",parts,{},threading.Event(),lambda *a:None)
            with mock.patch("local_hub.ask",return_value=dict(answer="요약")) as ask:
                self.assertFalse(analyze(["stable","old"])[1])
                self.assertTrue(analyze(["stable","old"])[1])
                self.assertFalse(analyze(["stable","new"])[1])
                self.assertEqual(ask.call_count,2)
                self.assertNotIn("stable",ask.call_args.args[1])


class TeamCodeTests(TestCase):
    def setUp(self):
        self.root=self.enter_temp()
        self.server=hub.make_server(self.root)
        self.addCleanup(self.server.server_close)
        self.server.workspace=self.root
        self.server.auto_analysis=True
        self.server.config.update(url="https://internal.example/v1/chat/completions",model="test")
        self.scope=("owner/example","main",["src"])
        self.calls=[]
        def ask(kind,payload,config):
            self.assertEqual(kind,"team_code")
            self.calls.append(json.loads(payload))
            return {"answer":json.dumps(dict(part="조회",completed="조회 조건 변경",in_progress=""))}
        patch=mock.patch.object(local_hub,"ask",side_effect=ask)
        self.ask=patch.start()
        self.addCleanup(patch.stop)

    def enter_temp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(directory.name)

    def stage(self,files):
        buf=BytesIO()
        with ZipFile(buf,"w") as z:
            for name,value in files.items():
                z.writestr("repo-main/"+name,value)
        raw=buf.getvalue()
        self.assertNotIn("team",hub.repo_snapshot(raw))
        snap=hub.repo_snapshot(raw,self.server,self.scope)
        self.assertNotIn("SELECT ",json.dumps(snap))
        return dict(repo=self.scope[0],branch=self.scope[1],folder="src",token=snap["team"]["src"])

    def analyze(self,entry):
        job=hub.AnalysisJob(self.server,dict(kind="team_code",entries=[entry]))
        job.run()
        return job.status()

    def test_first_then_diff(self):
        files={"src/a.sql":"SELECT 1","src/b.py":"stable = 7","other/c.py":"outside",
               "src/.env":"hidden","src/node_modules/m.js":"vendor","src/auth.py":"password='sensitive'",
               "src/binary.py":b"\x00bad","src/no.txt":"not-code","src/key.py":"-----BEGIN PRIVATE KEY-----"}
        entry=self.stage(files)
        result=self.analyze(entry)["results"][0]["answer"]
        self.assertEqual(result["mode"],"최초")
        self.assertEqual(result["count"],3)
        first=self.calls[-1]["records"]
        self.assertIn("SELECT 1",first)
        for word in ["outside","hidden","vendor","sensitive","not-code","PRIVATE KEY"]:
            self.assertNotIn(word,first)
        self.assertEqual(self.analyze(entry)["cached"],1)
        self.assertEqual(len(self.calls),1)
        files["src/a.sql"]="SELECT 2"
        files["src/new.py"]="print(42)"
        del files["src/auth.py"]
        entry=self.stage(files)
        result=self.analyze(entry)["results"][0]["answer"]
        self.assertEqual(result["mode"],"변경")
        self.assertEqual(result["paths"],["src/a.sql","src/auth.py","src/new.py"])
        diff=self.calls[-1]["records"]
        for word in ["-SELECT 1","+SELECT 2","추가","삭제"]:
            self.assertIn(word,diff)
        self.assertNotIn("stable",diff)
        self.assertEqual(self.calls[-1]["previous"]["part"],"조회")
        self.assertEqual(len(self.calls),2)

    def test_failure_and_stale(self):
        old=self.stage({"src/q.py":"a=1"})
        self.analyze(old)
        entry=self.stage({"src/q.py":"a=2"})
        self.assertEqual(self.analyze(old)["waiting"],1)
        with mock.patch.object(local_hub,"ask",return_value={"answer":"bad"}):
            self.assertEqual(self.analyze(entry)["failed"],1)
        self.assertEqual(self.analyze(entry)["failed"],0)
        self.assertIn("-a=1",self.calls[-1]["records"])
        removed=self.stage({"README.md":"empty"})
        self.assertEqual(self.analyze(removed)["results"][0]["answer"]["count"],0)
        self.assertIn("삭제",self.calls[-1]["records"])

    def test_resume(self):
        entry=self.stage({"src/a.py":"x=1\n"*6000})
        ask=self.ask.side_effect
        def interrupt(kind,payload,config):
            if len(self.calls)==1:
                raise RuntimeError()
            return ask(kind,payload,config)
        with mock.patch.object(local_hub,"ask",side_effect=interrupt):
            self.assertEqual(self.analyze(entry)["failed"],1)
        self.assertEqual(self.analyze(entry)["failed"],0)
        self.assertEqual([c["segment"] for c in self.calls],[1,2,3])

    def test_host_snapshot_and_public_refresh(self):
        from urllib.request import Request, urlopen
        from urllib.parse import quote
        import threading
        import time
        server=self.server
        t=threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        self.addCleanup(server.shutdown)
        def post(path,data,**extra):
            base="http://"+server.host
            headers={"Origin":base,"X-Hub-Key":server.key,**extra}
            req=Request(base+path,data if isinstance(data,bytes) else json.dumps(data).encode(),headers)
            with urlopen(req,timeout=5) as resp:
                return json.load(resp)
        buf=BytesIO()
        with ZipFile(buf,"w") as z:
            z.writestr("repo-main/src/test.sql","SELECT 1")
        raw=buf.getvalue()
        token=post("/snapshot",raw,**{"X-Team-Code":quote(json.dumps(["owner/example","main","src"]))})["team"]["src"]
        repo=dict(repo="owner/example",branch="main")
        with mock.patch.object(hub,"public_repos",return_value=["owner/example@main"]), mock.patch.object(hub.updater,"repo_download",return_value=raw):
            snap=post("/public-repos",dict(repo,teamFolders=["src"]))
        self.assertEqual(token,snap["team"]["src"])
        with mock.patch.object(hub,"public_repos",return_value=["owner/example@main"]), mock.patch.object(hub.updater,"repo_download",side_effect=ValueError("ZIP too large")) as download, mock.patch.object(hub.updater,"public_commit",return_value={"commit":"c"*40,"committedAt":123}):
            for _ in range(2):
                result=post("/public-repos",repo)
                self.assertTrue(result["limited"])
                self.assertNotIn("files",result)
            self.assertEqual(download.call_count,1)
        result=post("/auto-analysis",dict(kind="team_code",entries=[dict(repo,folder="src",token=token)]))
        for _ in range(100):
            if result["done"]:
                break
            time.sleep(.01)
            result=post("/auto-analysis",dict(job=result["job"]))
        self.assertEqual(result["results"][0]["answer"]["count"],1)
        self.assertNotIn("SELECT",json.dumps(result))


class CommitTests(TestCase):
    def test_verified_commit_summary(self):
        with TemporaryDirectory() as d,hub.make_server(Path(d)) as server:
            server.workspace=Path(d)
            server.config.update(url="https://internal.example/v1/chat/completions",model="test")
            server.windows_proxy=True
            sha='a'*40
            entry=dict(repo="owner/demo",branch="main",folder="src",commit=sha)
            def job():
                j=hub.AnalysisJob(server,dict(kind="commit_summary",entries=[entry]))
                j.run()
                return j.status()
            self.assertEqual(job()["waiting"],1)
            hub.public_repos(server,"owner/demo@main",True)
            self.assertEqual(job()["waiting"],1)
            server.commit_cache={("owner/demo",sha,None):(0,dict(subject="Update"))}
            obj=dict(sha=sha,files=[dict(filename="src/demo.sql",patch="+SELECT 2\n+password='unsafe'"),
                                   dict(filename="other/main.py",patch="unrelated")])
            with mock.patch("updater.windows_download",return_value=json.dumps(obj).encode()) as get, mock.patch("local_hub.ask",return_value={"answer":"조회 조건 변경"}) as ask:
                result=job()
                self.assertEqual(result["results"][0]["answer"]["basis"],"코드 변경 일부")
                self.assertIn("+SELECT 2",ask.call_args.args[1])
                for forbidden in ("unsafe","unrelated"):
                    self.assertNotIn(forbidden,ask.call_args.args[1])
                self.assertEqual(job()["cached"],1)
                self.assertEqual(ask.call_count,1)
                get.assert_called_once_with("https://api.github.com/repos/owner/demo/commits/"+sha)
                server.patches.clear()
                get.side_effect=TimeoutError()
                self.assertEqual(job()["results"][0]["answer"]["basis"],"커밋 제목만")

class DialogueAndContextTests(TestCase):
    def test_turn_cache_and_incremental_update(self):
        import threading
        config=dict(url="https://example.invalid/v1",model="demo")
        rows=[dict(role="user",text="private question",created=1),
              dict(role="assistant",text="private answer",created=2),
              dict(role="assistant",text="more private details",created=3)]
        def model(kind,payload,config):
            data=json.loads(payload)
            return {"answer":json.dumps([dict(id=r["id"],question="질문 요약" if r["question"] else "",answer="답변 요약" if r["answer"] else "") for r in data["records"]])}
        with TemporaryDirectory() as d,mock.patch("local_hub.ask",side_effect=model) as ask:
            root=Path(d);stop=threading.Event();progress=lambda *a:None
            result,cached=local_hub.analyze_dialogue(root,config,"ses_test",rows,stop,progress)
            self.assertEqual(result,[dict(question="질문 요약",answer="답변 요약",created=1)])
            self.assertFalse(cached)
            self.assertEqual(ask.call_count,1)
            self.assertTrue(local_hub.analyze_dialogue(root,config,"ses_test",rows,stop,progress)[1])
            rows.extend([dict(role="user",text="another question"),dict(role="assistant",text="another answer")])
            result,cached=local_hub.analyze_dialogue(root,config,"ses_test",rows,stop,progress)
            self.assertEqual(len(result),2)
            self.assertEqual(ask.call_count,2)
            self.assertNotIn("private answer",ask.call_args.args[1])
            self.assertNotIn("private answer","".join(p.read_text() for p in (root/".hub-analysis").iterdir()))

    def test_shared_state_keeps_private_transcript(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            r=dict(id="ses_test",type="OpenCode",title="Test",text="private transcript",rows=[dict(role="user",text="private transcript")],dialogue=[dict(question="요약",answer="답변")])
            data=dict(groups=[dict(name="미분류",items=[r])],repos=[])
            rev=local_hub.state(root)["revision"]
            local_hub.state(root,json.dumps(dict(revision=rev,data=data)).encode())
            shared=local_hub.state(root,shared=True)
            self.assertNotIn("private transcript",json.dumps(shared))
            self.assertIn("dialogue",json.dumps(shared))
            shared["data"]["groups"][0]["memo"]="edited"
            local_hub.state(root,json.dumps(shared).encode(),True)
            self.assertEqual(local_hub.state(root)["data"]["groups"][0]["items"][0]["text"],"private transcript")
            self.assertEqual(local_hub.state(root)["data"]["groups"][0]["memo"],"edited")

    def test_context_search_uses_summaries_and_sources(self):
        data=dict(hostName="나",personReports=[dict(name="팀원",text="증분 적재 키 선정",time=7)],
                  groups=[dict(name="업무",items=[dict(type="OpenCode",title="페이징",text="private transcript",insight=dict(goal="LIMS 페이지 조회"))])])
        result=local_hub.context_sources(data,"증분 적재 키 선정")
        self.assertEqual(result[0]["person"],"팀원")
        self.assertNotIn("private transcript",json.dumps(result))
        config=dict(url="https://example.invalid/v1",model="demo")
        with mock.patch("local_hub.ask",return_value=dict(answer="- 증분 적재 키 선정 [1]")) as ask:
            reply=local_hub.context_question(data,"증분 적재",config)
        self.assertEqual(reply["sources"][0]["id"],1)
        self.assertNotIn("private transcript",ask.call_args.args[1])
