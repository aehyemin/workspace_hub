"""Local OpenCode reader. Python 3.9+, no pip dependencies."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
import webbrowser

ROOT = Path(__file__).resolve().parent
SID = re.compile(r"ses_[A-Za-z0-9_-]{1,200}")


class ReaderError(Exception):
    pass


def cli(folder, *args):
    exe = shutil.which("opencode")
    if not exe:
        raise ReaderError("OpenCode를 찾지 못했어요. opencode가 동작하는 터미널에서 허브를 실행하세요.")
    try:
        result = subprocess.run(
            [exe, *args], cwd=folder, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=120, env={**os.environ, "NO_COLOR": "1"}
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ReaderError("OpenCode 실행 실패 또는 120초 초과. 실행 환경을 확인하세요.") from None
    if result.returncode:
        raise ReaderError("OpenCode 명령 실패. 터미널에서 opencode session --help를 확인하세요.")
    try:
        return json.loads(result.stdout.decode("utf-8-sig"))
    except ValueError:
        raise ReaderError("OpenCode가 읽을 수 있는 JSON을 반환하지 않았어요.") from None


def sessions(folder):
    data = cli(folder, "session", "list", "--format", "json")
    if isinstance(data, dict):
        data = data.get("sessions", data.get("data"))
    if not isinstance(data, list):
        raise ReaderError("세션 목록 형식을 확인할 수 없어요.")
    rows = []
    for item in data:
        if not isinstance(item, dict) or not SID.fullmatch(str(item.get("id", ""))):
            continue
        stamp = item.get("time") or {}
        rows.append(dict(id=item["id"], title=str(item.get("title") or item["id"]),
                         updated=item.get("updated") or (stamp.get("updated") if isinstance(stamp, dict) else None)))
    if data and not rows:
        raise ReaderError("지원하는 세션 ID를 찾지 못했어요.")
    return rows


def transcript(data):
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list):
        raise ReaderError("세션 내보내기 형식을 확인할 수 없어요.")
    rows = []
    for item in messages:
        if not isinstance(item, dict):
            continue
        info = item.get("info") or item
        role = info.get("role") or info.get("type")
        if role not in ("user", "assistant"):
            continue
        parts = item.get("parts") or item.get("content") or []
        if isinstance(parts, str):
            parts = [dict(type="text", text=parts)]
        body = [p["text"] for p in parts if isinstance(p, dict) and p.get("type") == "text"
                and not p.get("synthetic") and isinstance(p.get("text"), str)]
        if not body and isinstance(item.get("text"), str):
            body = [item["text"]]
        text = "\n".join(body)
        if text.strip():
            stamp = info.get("time") or {}
            rows.append(dict(role=role, text=text, created=stamp.get("created") if isinstance(stamp, dict) else None))
    if messages and not rows:
        raise ReaderError("표시할 사용자 또는 모델의 텍스트를 찾지 못했어요.")
    return rows


def conversation(folder, sid):
    if not isinstance(sid, str) or not SID.fullmatch(sid):
        raise ReaderError("잘못된 세션 ID입니다.")
    try:
        data = cli(folder, "session", "export", sid)
    except ReaderError:
        data = cli(folder, "export", sid)
    return transcript(data)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        if self.path == "/":
            html = (ROOT / "index.html").read_text(encoding="utf8")
            html = html.replace("<!--local-reader-->", '<script src="/reader.js"></script>')
            return self.send(200, "text/html", html.encode())
        if self.path == "/reader.js":
            js = (ROOT / "reader.js").read_text(encoding="utf8").replace("LOCAL_KEY", self.server.key)
            return self.send(200, "text/javascript", js.encode())
        self.send_error(404)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get("X-Hub-Key") != self.server.key):
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 512:
                return self.send_error(400)
            if self.path == "/sessions":
                rows = sessions(self.server.folder)
                self.server.ids = {r["id"] for r in rows}
            elif self.path == "/conversation":
                sid = self.rfile.read(length).decode("ascii")
                if sid not in self.server.ids:
                    raise ReaderError("목록을 다시 읽고 세션을 선택하세요.")
                rows = conversation(self.server.folder, sid)
            else:
                return self.send_error(404)
            self.send(200, "application/json", json.dumps(rows, ensure_ascii=False).encode())
        except (ValueError, TypeError, AttributeError, ReaderError) as e:
            msg = str(e) if isinstance(e, ReaderError) else "세션 데이터 형식을 확인하세요."
            self.send(400, "application/json", json.dumps({"error": msg}).encode())


def make_server(folder):
    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.folder = folder
    server.host = "127.0.0.1:" + str(server.server_port)
    server.key = secrets.token_hex(24)
    server.ids = set()
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default=Path.cwd(), type=Path)
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error("Project directory not found")
    with make_server(args.project.resolve()) as app:
        url = "http://" + app.host + "/"
        print(url, "  Ctrl+C to stop", flush=True)
        webbrowser.open(url)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
