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
