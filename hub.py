"""Local OpenCode reader. Python 3.9+, no pip dependencies."""
import argparse
import threading
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
from contextlib import closing
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
import webbrowser
import notes
import local_hub
import connections
import key_store
import updater
import handoff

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


def desktop_path():
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local"/"share")
    return Path(os.environ.get("OPENCODE_DB") or base/"opencode"/"opencode.db")


def desktop_v2_messages(db, sid, directory):
    """Messages are ordered by seq. Some releases store assistant parts separately."""
    messages = {}
    for mid, role, created, raw in db.execute(
            "SELECT id,type,time_created,data FROM session_message "
            "WHERE session_id=? AND type IN ('user','assistant') ORDER BY seq,id", (sid,)):
        data = json.loads(raw)
        content = data.get("content") or []
        if isinstance(content, str):
            content = [dict(type="text", text=content)]
        parts = [p for p in content if isinstance(p,dict) and not p.get("ignored")]
        messages[mid] = dict(info=dict(role=role,time=dict(created=created)),
                             text=data.get("text"), parts=parts)
    if db.execute("PRAGMA table_info(session_part)").fetchone():
        split = {}
        for mid, kind, raw in db.execute(
                "SELECT message_id,type,data FROM session_part "
                "WHERE session_id=? AND type IN ('text','tool','tool-call') ORDER BY message_id,ordinal", (sid,)):
            if mid in messages and messages[mid]["info"]["role"] == "assistant":
                part = json.loads(raw)
                if not part.get("ignored"):
                    split.setdefault(mid, []).append(dict(part,type=kind))
        for mid, parts in split.items():
            # A message may also contain a copy of the same parts.
            if not any(p.get("type") in ("text","tool","tool-call") for p in messages[mid]["parts"]):
                messages[mid]["parts"] = parts
    return transcript(dict(info=dict(directory=directory),messages=list(messages.values())))


def desktop_rows(db, sid):
    rows = {}
    recognized = False
    for table in ("session_v2", "session"):
        cols = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if not {"id","title","directory","parent_id","time_updated"} <= cols:
            continue
        recognized = True
        sql = f"SELECT id,title,directory,time_updated FROM {table} WHERE parent_id IS NULL"
        if "time_archived" in cols:
            sql += " AND time_archived IS NULL"
        if sid is not None:
            row = db.execute(sql+" AND id=?", (sid,)).fetchone()
            if row:
                return table, row[2]
            continue
        for i,t,d,u in db.execute(sql+" ORDER BY time_updated DESC"):
            if isinstance(i,str) and SID.fullmatch(i):
                rows.setdefault(i,dict(id=i,title=t or i,directory=d or "",updated=u))
    if not recognized:
        raise ReaderError("OpenCode 대화방 테이블을 찾지 못했어. 진단 결과에서 Schema와 Missing을 확인해.")
    if sid is not None:
        raise ReaderError("대화방 목록을 다시 읽고 선택해.")
    return list(rows.values())


def desktop_sessions(sid=None):
    """Read top-level local conversations only, with no CLI project filter."""
    path = desktop_path()
    if (not path.is_absolute() or path.as_posix().startswith("//") or not path.is_file()):
        raise ReaderError("로컬 OpenCode DB를 찾지 못했어. opencode debug paths db로 위치를 확인해. 조회 경로 · "+str(path))
    try:
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            if sid is None:
                return desktop_rows(db, None)
            table, directory = desktop_rows(db, sid)
            if table == "session_v2":
                return desktop_v2_messages(db, sid, directory)
            messages = {}
            for mid, created, raw in db.execute(
                    "SELECT id,time_created,data FROM message WHERE session_id=? ORDER BY time_created,id", (sid,)):
                info = json.loads(raw)
                if info.get("role") in ("user","assistant"):
                    messages[mid] = dict(info=dict(role=info["role"],time=dict(created=created)),parts=[])
            for mid, raw in db.execute(
                    "SELECT message_id,data FROM part WHERE session_id=? ORDER BY time_created,id", (sid,)):
                if mid in messages:
                    part = json.loads(raw)
                    if part.get("type") in ("text","tool","tool-call") and not part.get("ignored"):
                        messages[mid]["parts"].append(part)
            return transcript(dict(info=dict(directory=directory),messages=list(messages.values())))
    except (sqlite3.Error, ValueError, AttributeError, TypeError) as exc:
        raise ReaderError("로컬 DB 형식 또는 읽기 권한을 확인해. 작업 폴더 조회도 사용할 수 있어.") from exc


def changes(parts, root=None):
    """Collect evidence of completed edits, never shell arguments or tool output."""
    found = []
    for part in parts:
        if not isinstance(part, dict) or part.get("type") not in ("tool", "tool-call"):
            continue
        state = part.get("state") or {}
        if not isinstance(state,dict) or state.get("status") not in ("completed","success"):
            continue
        tool = part.get("tool") or part.get("name")
        if tool not in ("edit","write","multiedit","apply_patch"):
            continue
        inp = state.get("input") or part.get("input") or {}
        if not isinstance(inp,dict):
            continue
        paths = [inp.get("filePath") or inp.get("path")]
        patch = inp.get("patchText")
        if tool == "apply_patch" and isinstance(patch,str):
            paths = re.findall(r"(?m)^\*\*\* (?:Update|Add) File: (.+)$",patch)
        for path in paths:
            if not isinstance(path,str) or not path.strip():
                continue
            path=path.strip().replace(chr(92),"/")
            if root and isinstance(root,str):
                prefix=root.replace(chr(92),"/").rstrip("/")+"/"
                if path.startswith(prefix):
                    path=path[len(prefix):]
            stamp=state.get("time") or {}
            row=dict(path=path,modified_at=stamp.get("end") if isinstance(stamp,dict) else None)
            for field in ("sha256","base_sha256"):
                value=(state.get("metadata") or {}).get(field) if isinstance(state.get("metadata"),dict) else None
                if isinstance(value,str) and re.fullmatch(r"[a-fA-F0-9]{64}",value):
                    row[field]=value.lower()
            if tool=="write" and isinstance(inp.get("content"),str):
                row["sha256"]=hashlib.sha256(inp["content"].encode()).hexdigest()
            found.append(row)
    return found


def transcript(data):
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list):
        raise ReaderError("세션 내보내기 형식을 확인할 수 없어요.")
    rows = []
    meta = data.get("info") or data.get("session") or {}
    root = meta.get("directory") if isinstance(meta,dict) else None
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
        edits = changes(parts, root) if role=="assistant" else []
        if text.strip() or edits:
            stamp = info.get("time") or {}
            created=stamp.get("created") if isinstance(stamp,dict) else None
            rows.append(dict(role=role, text=text or "파일 수정 · "+", ".join(e["path"] for e in edits),
                             edits=edits, created=created))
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


def repo_settings(server,raw=b""):
    """Keep host registrations separate from the shared conversation bundle."""
    path=server.workspace/".hub-repositories.json"
    if path.exists() and (not notes.local_file(path) or path.stat().st_size>32*1024*1024):
        raise ReaderError("저장소 연결 파일을 확인해.")
    previous=path.read_bytes() if path.exists() else b""
    revision=hashlib.sha256(previous).hexdigest()
    if not raw:
        return dict(revision=revision,items=json.loads(previous) if previous else None)
    payload=json.loads(raw)
    if revision!=payload.get("revision"):
        raise ReaderError("다른 탭에서 저장소 설정을 바꿨어. 새로고침 후 다시 적용해.")
    items=payload["items"]
    if not isinstance(items,list):
        raise ValueError("repositories")
    clean=[]
    for row in items:
        if row["who"] not in ("내 저장소","팀 저장소"):
            raise ValueError("repository type")
        fields=("who","repo","branch","folder","person","commit","file")
        item={k:row.get(k,"") for k in fields}
        if not all(isinstance(v,str) for v in item.values()):
            raise ValueError("repository field")
        files=row.get("files")
        if files is not None:
            if not isinstance(files,list) or len(files)>20000 or not all(isinstance(pair,list) and len(pair)==2 and all(isinstance(x,str) for x in pair) for pair in files):
                raise ValueError("repository files")
            item["files"]=files
        clean.append(item)
    content=json.dumps(clean,ensure_ascii=False,separators=(",",":")).encode()
    if len(content)>32*1024*1024:
        raise ReaderError("저장소 설정이 32MB를 초과했어.")
    if previous!=content:
        updater.replace(path,content)
    return dict(revision=hashlib.sha256(content).hexdigest())


def public_repos(server, key=None, enabled=False):
    """Keep opt-ins outside the team-editable workspace state."""
    path=server.workspace/".hub-public-repos.json"
    current=[]
    if path.exists():
        if not notes.local_file(path) or path.stat().st_size>32768:
            raise ReaderError("자동 조회 설정 파일을 확인해.")
        current=json.loads(path.read_text("utf8"))
        if not isinstance(current,list):
            raise ReaderError("자동 조회 설정 형식을 확인해.")
    if key is not None:
        current=[v for v in current if v!=key]
        if enabled:
            current.append(key)
        payload=json.dumps(current).encode()
        if len(payload)>32768:
            raise ReaderError("자동 조회 등록 한도를 초과했어.")
        updater.replace(path,payload)
    return current


def repo_snapshot(raw,server=None,team=None):
    snap=notes.snapshot(raw)
    if server and team and server.auto_analysis and server.workspace:
        name,branch,folders=team
        if not isinstance(folders,list) or not all(isinstance(x,str) for x in folders):
            raise ValueError("folders")
        snap["team"]={}
        for folder in dict.fromkeys(folders):
            sources,skipped=notes.team_sources(raw,folder)
            present=sorted(p for p in snap["files"] if not folder or p.startswith(folder+"/"))
            snap["team"][folder]=local_hub.stage_code(server.workspace,[name,branch,folder],sources,skipped,present)
    try:
        snap["reviews"]=notes.review_zip(raw)
    except (ValueError,TypeError,RecursionError,AttributeError):
        snap["reviews"]=[]
    return snap


class AnalysisJob:
    def __init__(self,server,payload):
        self.root=server.workspace
        self.config=dict(server.config)
        self.stop=threading.Event()
        self.key=secrets.token_hex(16)
        self.server=server
        self.kind=payload.get("kind")
        self.scope=(getattr(server,"gpt_project",""),getattr(server,"local_analysis",False))
        self.entries=payload.get("entries")
        if self.kind not in ("session_summary","work_summary","team_code","person_summary","commit_summary","dialogue_summary") or not isinstance(self.entries,list):
            raise ReaderError("분석 대상을 확인해.")
        self.areas=payload.get("areas",[])
        self.existing=payload.get("existing",[])
        if not all(isinstance(v,list) and all(isinstance(name,str) for name in v)
                   for v in (self.areas,self.existing)):
            raise ReaderError("업무 목록을 확인해.")
        self.restore=bool(payload.get("restore"))
        self.waiting=0
        self.allowed=server.desktop_ids.copy()
        self.results=[]
        self.cached=0
        self.failures=0
        self.error=""
        self.progress=""
        self.done=False

    def status(self):
        return dict(job=self.key,done=self.done,stopped=self.stop.is_set(),total=len(self.entries),
                    processed=len(self.results)+self.failures+self.waiting,waiting=self.waiting,failed=self.failures,cached=self.cached,
                    detail=self.progress,error=self.error,results=self.results if self.done or self.kind=="dialogue_summary" else [])

    def advance(self,start,end,total):
        self.progress=f"{start+1}~{end} / {total} 구간"

    def one(self,entry):
        if self.kind=="commit_summary":
            repo,branch,sha,folder=(entry[k] for k in ("repo","branch","commit","folder"))
            key=repo+"@"+branch
            if key not in public_repos(self.server):
                raise local_hub.AnalysisPending()
            meta=self.server.__dict__.get("commit_cache",{}).get((repo,sha,None),(0,{}))[1]
            if not meta:
                meta=self.server.__dict__.get("branch_evidence",{}).get((key,sha),{})
            if not meta:
                raise local_hub.AnalysisPending()
            cache=self.server.__dict__.setdefault("patches",{})
            ident=(repo,sha,folder)
            if ident not in cache:
                try:
                    files=updater.commit_files(repo,sha,self.server.windows_proxy,folder)
                    if len(cache)>=64:
                        cache.pop(next(iter(cache)))
                    cache[ident]=files
                except (ValueError,KeyError,TypeError,OSError,AttributeError):
                    files=[]
            else:
                files=cache[ident]
            basis="코드 변경 일부" if any(f.get("excerpt") for f in files) else "변경 파일과 제목" if files else "커밋 제목만"
            content=[json.dumps(dict(repo=repo,folder=folder,subject=meta["subject"],basis=basis),ensure_ascii=False)]
            content.extend(json.dumps(f,ensure_ascii=False) for f in files)
            units=[v[i:i+5000] for v in content for i in range(0,len(v),5000)]
            answer,cached=local_hub.analyze_cached(self.root,self.config,self.kind,[*ident,local_hub._digest(content)],units,
                {"commit":sha},self.stop,self.advance,self.restore)
            self.cached+=int(cached)
            return {"text":answer,"basis":basis}
        if self.kind=="team_code":
            answer,cached=local_hub.analyze_team(self.root,self.config,entry,self.stop,self.advance)
            self.cached+=int(cached)
            return answer
        name=entry["name"]
        if not isinstance(name,str):
            raise ValueError()
        if self.kind=="dialogue_summary":
            sid=entry["id"]
            if not SID.fullmatch(sid):raise ValueError()
            if sid in self.allowed:rows=desktop_sessions(sid)
            elif sid in self.server.ids:rows=conversation(self.server.folder,sid)
            else:raise local_hub.AnalysisPending()
            answer,cached=local_hub.analyze_dialogue(self.root,self.config,sid,rows,self.stop,self.advance,self.restore)
            self.cached+=int(cached)
            return answer
        if self.kind=="session_summary":
            sid=entry["id"]
            if sid not in self.allowed or not SID.fullmatch(sid):
                raise ValueError()
            rows=desktop_sessions(sid)
            units=list(local_hub._segments(rows))
            meta=dict(title=name[:300],areas=self.areas,existing=self.existing[:100])
            identity=sid
        else:
            content=entry["content"]
            if not isinstance(content,list) or not all(isinstance(v,str) for v in content):
                raise ValueError()
            units=[v[i:i+5000] for v in content for i in range(0,len(v),5000)]
            meta=dict(task=name[:200])
            identity=[name,*self.scope] if any(self.scope) else name
            if self.kind=="person_summary":
                meta={"scope":"한 사람의 자료"}
                identity=[identity,local_hub._digest(content)]
        answer,cached=local_hub.analyze_cached(self.root,self.config,self.kind,identity,units,meta,
                                               self.stop,self.advance,self.restore)
        self.cached+=int(cached)
        return answer

    def run(self):
        try:
            for i,entry in enumerate(self.entries):
                if self.stop.is_set():
                    break
                self.progress=""
                try:
                    self.results.append(dict(index=i,answer=self.one(entry)))
                except local_hub.AnalysisPending:
                    self.waiting+=1
                except local_hub.AnalysisStopped:
                    break
                except Exception as exc:
                    self.failures+=1
                    code=getattr(getattr(exc,"response",None),"status_code",None)
                    if isinstance(exc,local_hub.InvalidSummary):
                        self.error="모델 응답 형식 확인 필요"
                    elif isinstance(exc,ImportError):
                        self.error="Python httpx 설치 필요"
                        break
                    elif isinstance(code,int):
                        self.error=local_hub.gateway_error(exc)
                        if code in (401,403,404,429) or code>=500:
                            break
                    elif type(exc).__name__ in ("ConnectError","ConnectTimeout","ReadTimeout","ProxyError"):
                        self.error="게이트웨이 연결 또는 응답 시간 확인 필요"
                        break
                    else:
                        self.error="대화 형식, 저장 권한 또는 모델 응답 확인 필요"
        finally:
            self.done=True


def analysis_request(server,request):
    if not server.auto_analysis or not local_hub.gateway(server.config):
        raise ReaderError("설정에서 사내 모델 자동 분석을 켜 줘.")
    job=getattr(server,"analysis_job",None)
    if request.get("job"):
        if not job or request["job"]!=job.key:
            raise ReaderError("진행 상태가 바뀌었어. 다시 분석해.")
        if request.get("stop"):
            job.stop.set()
    else:
        if job and not job.done:
            raise ReaderError("진행 중인 분석이 끝나면 다시 시도해.")
        job=server.analysis_job=AnalysisJob(server,request)
        if not job.restore and job.kind=="session_summary" and job.entries:
            updater.replace(server.workspace/".hub-analysis-started",b"1")
        threading.Thread(target=job.run,daemon=True).start()
    return job.status()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not connections.authorized(self):return
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        if self.path == "/":
            html = (ROOT / "index.html").read_text(encoding="utf8")
            html = html.replace("<!--local-reader-->", '<script src="/reader.js"></script>')
            return self.send(200, "text/html", html.encode())
        if self.path == "/reader.js":
            js = (ROOT / "reader.js").read_text(encoding="utf8").replace("LOCAL_KEY", self.server.key)
            js = "window.importProject="+json.dumps(getattr(getattr(self.server,"owner",self.server),"gpt_project",""))+";\n"+js
            js = "window.teamView="+json.dumps(hasattr(self.server,"owner"))+";\n"+js
            return self.send(200, "text/javascript", js.encode())
        self.send_error(404)

    def do_POST(self):
        if not connections.authorized(self):return
        shared=hasattr(self.server,"owner")
        if shared and self.path not in ("/state","/snapshot","/gpt-zip","/local","/revision","/context-chat"):
            return self.send_error(403)
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != getattr(self.server,"origin","http://" + self.server.host) or
                self.headers.get("X-Hub-Key") != self.server.key):
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= (64 * 1024 * 1024 if self.path in ("/gpt-zip","/snapshot") else 32*1024*1024 if self.path in ("/state","/auto-analysis","/repo-settings") else 256000 if self.path=="/analyze" else 32768):
                return self.send_error(400)
            if self.path in ("/update","/check-github"):
                if not length:
                    try:
                        rows=updater.check(self.server,ROOT,self.server.auto_update or self.path=="/check-github")
                    except Exception:
                        raise ReaderError("업데이트 폴더와 설치 파일을 확인해. ZIP은 40개 이하로 보관해.") from None
                else:
                    if self.server.team:
                        raise ReaderError("설정에서 팀 공유를 중지한 뒤 적용해.")
                    try:
                        request=json.loads(self.rfile.read(length))
                        rows=updater.install(ROOT,self.server.workspace,request["stamp"],self.server)
                    except Exception:
                        raise ReaderError("설치하지 못했어. ZIP 변경, 파일 권한 및 .hub-backups 폴더를 확인해.") from None
                    self.server.restart=True
            elif self.path in ("/settings","/team","/probe"):
                payload=json.loads(self.rfile.read(length)) if length else {}
                try:
                    if self.path=="/probe":
                        rows=connections.probe(self.server,payload)
                    elif self.path=="/team":
                        rows=connections.team(self.server,payload,Handler)
                    elif length:
                        rows=connections.configure(self.server,payload,ROOT)
                    else:
                        rows=connections.settings(self.server)
                        rows["repoSettings"]=repo_settings(self.server)
                        try:
                            rows["repoSettings"]["approved"]=public_repos(self.server)
                        except (ValueError,OSError,ReaderError):
                            rows["pathWarning"]="자동 조회 설정을 확인해. 저장소 등록 정보는 유지돼."
                except (connections.TeamError, key_store.StoreError) as exc:
                    raise ReaderError(str(exc)) from None
                except (KeyError,ValueError,TypeError,OSError,OverflowError,RuntimeError):
                    raise ReaderError("사내 고정 IP, 포트, 인증서와 개인 키 경로를 확인해." if self.path=="/team" else "로컬 경로와 HTTPS 주소, 모델 ID를 확인해. 폴더 변경 전에는 팀 공유를 꺼야 해.") from None
            elif self.path == "/repo-settings":
                with self.server.lock:
                    rows=repo_settings(self.server,self.rfile.read(length))
            elif self.path == "/revision":
                path = self.server.workspace / ".hub-state.json"
                if path.exists() and (not notes.local_file(path) or path.stat().st_size>32*1024*1024):
                    raise ReaderError("저장 파일을 확인해.")
                rows=hashlib.sha256(path.read_bytes() if path.exists() else b"").hexdigest()
            elif self.path == "/state":
                try:
                    raw=self.rfile.read(length)
                    with self.server.lock:
                        if shared and self.server.owner.team is not self.server:
                            return self.send_error(403)
                        rows = local_hub.state(self.server.workspace,raw,shared)
                        if shared:
                            rows.pop("handoffs",None)
                        elif not length and rows.get("data"):
                            rows["handoffs"]={str(i):{"path":str(handoff.folder(self.server.workspace,g["name"]))}
                                for i,g in enumerate(rows["data"]["groups"]) if i and g.get("handoff")}
                except (ValueError,TypeError,KeyError,OSError,RecursionError,AttributeError,IndexError):
                    raise ReaderError("로컬 업무 파일을 확인해. 저장 한도는 32MB야.") from None
            elif self.path == "/context-chat":
                payload=json.loads(self.rfile.read(length))
                question=payload.get("question","")
                history=payload.get("history",[])
                if not isinstance(question,str) or not 0<len(question.strip())<=1000 or not isinstance(history,list) or len(history)>2 or any(not isinstance(q,str) or len(q)>1000 for q in history):
                    raise ReaderError("질문은 1000자 이내로 입력해.")
                owner=getattr(self.server,"owner",self.server)
                if shared and owner.team is not self.server:return self.send_error(403)
                with self.server.lock:
                    data=local_hub.state(self.server.workspace,shared=True).get("data") or {}
                rows=local_hub.context_question(data,question.strip(),owner.config,history,owner.local_analysis)
            elif self.path == "/local":
                rows = dict(root="",files=[],model={}) if shared else dict(root=str(self.server.workspace or ""),files=local_hub.files(self.server.workspace),
                            model=local_hub.gateway(self.server.config))
            elif self.path == "/flow":
                try:
                    rows=local_hub.flow(self.server.workspace, self.rfile.read(length).decode("utf8"))
                except (OSError,ValueError,RecursionError):
                    raise ReaderError("DataStage 폴더의 JSON 형식과 크기(32MB 이하)를 확인해.") from None
            elif self.path == "/auto-analysis":
                rows=analysis_request(self.server,json.loads(self.rfile.read(length)))
            elif self.path == "/analyze":
                payload=json.loads(self.rfile.read(length))
                try:
                    rows=local_hub.ask(payload["kind"],payload["content"],self.server.config)
                except ImportError:
                    raise ReaderError("모델 분석에는 Python httpx 패키지가 필요해.") from None
                except Exception as exc:
                    raise ReaderError(local_hub.gateway_error(exc)) from None
            elif self.path == "/notes":
                folder = self.rfile.read(length).decode("utf8").strip().strip('"')
                target = Path(folder) if folder else self.server.vault
                if not target:
                    raise ReaderError("설정에서 Obsidian 보관함 경로를 먼저 입력해.")
                if not target.is_absolute() or (os.name == "nt" and str(target).startswith(chr(92)*2)):
                    raise ReaderError("로컬 보관함의 전체 경로를 입력해.")
                try:
                    rows = notes.scan(target)
                except (OSError, ValueError, RuntimeError):
                    raise ReaderError("보관함 경로와 읽기 권한을 확인해.") from None
                self.server.vault = target
            elif self.path == "/public-repos":
                if not length:
                    rows=public_repos(self.server)
                else:
                    req=json.loads(self.rfile.read(length))
                    name,branch=req.get("repo",""),req.get("branch","")
                    try:
                        updater.repo_url(name,branch)
                    except ValueError:
                        raise ReaderError("GitHub 저장소명과 브랜치를 확인해.") from None
                    key=name+"@"+branch
                    if "enabled" in req:
                        rows=public_repos(self.server,key,req["enabled"] is True)
                    elif key in public_repos(self.server):
                        limited=getattr(self.server,"oversized_repos",{})
                        self.server.oversized_repos=limited
                        latest=updater.public_commit(self.server,name,"",branch) if key in limited else {}
                        try:
                            if latest and latest["commit"]==limited.get(key):
                                raise ValueError("ZIP too large")
                            raw=updater.repo_download(name,branch,self.server.windows_proxy)
                        except Exception as exc:
                            if str(exc)!="ZIP too large":
                                raise ReaderError(updater.download_error(exc,self.server.windows_proxy)+" · ZIP 선택으로도 갱신할 수 있어.") from None
                            rows=latest or updater.public_commit(self.server,name,"",branch)
                            if not rows:
                                raise ReaderError("ZIP 64MB 초과 · 커밋 조회도 실패했어. GitHub에서 브랜치를 확인해.") from None
                            evidence=self.server.__dict__.setdefault("branch_evidence",{})
                            if len(evidence)>=128:
                                evidence.pop(next(iter(evidence)))
                            evidence[key,rows["commit"]]=dict(rows)
                            limited[key]=rows["commit"]
                            rows["limited"]=True
                        else:
                            limited.pop(key,None)
                            try:
                                rows=repo_snapshot(raw,self.server,(name,branch,req.get("teamFolders")) if req.get("teamFolders") else None)
                                rows.update(updater.public_commit(self.server,name,rows["commit"]))
                            except ValueError:
                                raise ReaderError("압축 해제 후 256MB 이하, 파일 2만 개 이하인 GitHub ZIP인지 확인해.") from None
                    else:
                        raise ReaderError("호스트에서 자동 조회를 먼저 켜 줘.")
            elif self.path == "/snapshot":
                try:
                    team=None
                    if not shared and self.headers.get("X-Team-Code"):
                        from urllib.parse import unquote
                        name,branch,folder=json.loads(unquote(self.headers["X-Team-Code"]))
                        team=(name,branch,[folder])
                    rows = repo_snapshot(self.rfile.read(length),self.server,team)
                except ValueError:
                    raise ReaderError("ZIP 형식과 크기를 확인해. 압축 해제 기준 최대 256MB, 2만 파일까지 지원해.") from None
            elif self.path == "/gpt-zip":
                try:
                    rows = notes.review_zip(self.rfile.read(length))
                except ValueError:
                    raise ReaderError("ZIP 안의 .agent/context.json, review.json 또는 tasks.json을 확인해.") from None
            elif self.path == "/desktop-sessions":
                rows = desktop_sessions()
                self.server.desktop_ids = {r["id"] for r in rows}
            elif self.path == "/desktop-conversation":
                sid = self.rfile.read(length).decode("ascii")
                if sid not in self.server.desktop_ids:
                    raise ReaderError("대화방 목록을 다시 읽고 선택해.")
                rows = desktop_sessions(sid)
            elif self.path == "/sessions":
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
        except (ValueError, TypeError, AttributeError, ReaderError, OSError, RecursionError) as e:
            msg = str(e) if isinstance(e, ReaderError) else "세션 데이터 형식을 확인하세요."
            self.send(400, "application/json", json.dumps({"error": msg}).encode())


def make_server(folder):
    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.folder = folder
    server.restart = False
    server.vault = None
    server.workspace = None
    server.host = "127.0.0.1:" + str(server.server_port)
    server.key = secrets.token_hex(24)
    server.ids = set()
    server.desktop_ids = set()
    connections.init(server)
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default=Path.cwd(), type=Path)
    parser.add_argument("--workspace", type=Path, default=Path.home()/"WorkspaceHub-Local")
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error("Project directory not found")
    with make_server(args.project.resolve()) as app:
        app.workspace = local_hub.prepare(args.workspace, ROOT)
        try:
            connections.restore(app,ROOT)
        except (ValueError,TypeError,KeyError,OSError,AttributeError):
            print("Saved paths unavailable. Check settings.")
        import sys
        if "--project" in sys.argv:app.folder=args.project.resolve()
        if "--workspace" in sys.argv:app.workspace=local_hub.prepare(args.workspace,ROOT)
        print("Local workspace:", app.workspace, flush=True)
        url = "http://" + app.host + "/"
        print(url, "  Ctrl+C to stop", flush=True)
        webbrowser.open(url)
        try:
            while not app.restart:
                app.handle_request()
        except KeyboardInterrupt:
            pass
        finally:
            connections.team(app,{"stop":True},Handler)
    if app.restart:
        print("Restarting Workspace Hub...",flush=True)
        os.execv(sys.executable,[sys.executable,"-B",str(ROOT/"hub.py"),*sys.argv[1:]])
