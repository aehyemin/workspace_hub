import unittest
from unittest.mock import patch
import threading
import json
import urllib.request
from pathlib import Path
import hub


class ReaderTests(unittest.TestCase):
    def test_messages(self):
        rows = hub.transcript({"messages":[
            {"type":"user","text":"질문"},
            {"type":"assistant","content":[{"type":"text","text":"답변"},{"type":"reasoning","text":"ignored"}]},
            {"info":{"role":"user"},"parts":[{"type":"text","text":"다음"}]},
            {"info":{"role":"assistant"},"parts":[{"type":"tool","text":"ignored"},{"type":"text","text":"끝"}]}
        ]})
        self.assertEqual([r["text"] for r in rows], ["질문","답변","다음","끝"])

    def test_desktop(self):
        import tempfile
        import sqlite3
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"opencode.db"
            with patch("hub.desktop_path", return_value=path):
                with self.assertRaises(hub.ReaderError):
                    hub.desktop_sessions()
                self.assertFalse(path.exists())
                db=sqlite3.connect(path)
                db.executescript("""
                    CREATE TABLE session(id,title,directory,time_updated,parent_id,time_archived);
                    CREATE TABLE message(id,session_id,time_created,data);
                    CREATE TABLE part(id,session_id,message_id,time_created,data);
                    INSERT INTO session VALUES ('ses_a','하나','/a',1,NULL,NULL),
                      ('ses_b','둘','/b',2,NULL,NULL),('ses_c','하위','/a',3,'ses_a',NULL),
                      ('ses_d','보관','/b',4,NULL,123);
                    INSERT INTO message VALUES ('m','ses_a',1,'{"role":"user"}'),('n','ses_a',2,'{"role":"assistant"}');
                    INSERT INTO part VALUES ('p','ses_a','m',1,'{"type":"text","text":"질문"}'),
                      ('q','ses_a','n',2,'{"type":"reasoning","text":"hidden"}'),
                      ('r','ses_a','n',3,'{"type":"text","text":"답변"}');
                """)
                db.close()
                before=path.read_bytes()
                self.assertEqual([r["directory"] for r in hub.desktop_sessions()],["/b","/a"])
                self.assertEqual([m["text"] for m in hub.desktop_sessions("ses_a")],["질문","답변"])
                with self.assertRaises(hub.ReaderError):
                    hub.desktop_sessions("ses_c")
                self.assertEqual(before,path.read_bytes())

    def test_legacy(self):
        with patch("hub.cli",side_effect=[hub.ReaderError(),{"messages":[]}]) as cli:
            self.assertEqual(hub.conversation(".", "ses_test"), [])
            cli.assert_called_with(".", "export", "ses_test")
        with self.assertRaises(hub.ReaderError):
            hub.conversation(".", "ses_id & echo")

    def test_local_server(self):
        with hub.make_server(Path.cwd()) as app:
            thread = threading.Thread(target=app.serve_forever,daemon=True)
            thread.start()
            self.addCleanup(app.shutdown)
            origin = "http://"+app.host

            def call(path, sid="", key=app.key):
                req = urllib.request.Request(origin+path, data=sid.encode(),
                    headers={"Origin": origin,"X-Hub-Key": key})
                with urllib.request.urlopen(req,timeout=3) as response:
                    return json.load(response)

            try:
                with urllib.request.urlopen(origin) as response:
                    self.assertIn(b'/reader.js',response.read())
                with self.assertRaises(urllib.error.HTTPError) as e:
                    call("/sessions",key="invalid")
                self.assertEqual(e.exception.code,403)
                with self.assertRaises(urllib.error.HTTPError):
                    call("/conversation","ses_unlisted")
                with patch("hub.cli",side_effect=[[{"id":"ses_a","title":"테스트"}],
                    {"messages":[{"type":"user","text":str(i)} for i in range(1001)]}]):
                    self.assertEqual(call("/sessions")[0]["title"],"테스트")
                    rows = call("/conversation","ses_a")
                    self.assertEqual(len(rows),1001)
                    self.assertEqual(rows[-1]["text"],"1000")
            finally:
                app.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
