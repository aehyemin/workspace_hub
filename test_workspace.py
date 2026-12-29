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
