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
