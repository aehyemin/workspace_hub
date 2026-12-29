"""Local administrator settings and an optional authenticated LAN listener."""
import base64
import ipaddress
import json
import os
from pathlib import Path
import secrets
import ssl
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import local_hub
import key_store
from notes import local_file


def path(value, directory=True, create=False):
    value = value.strip().strip('"')
    p = Path(value)
    if value.startswith(("//", "\\\\")) or not p.is_absolute() or p == p.parent:
        raise ValueError("local path")
    if not create and not (p.is_dir() if directory else p.is_file()):
        raise ValueError("missing")
    return p.resolve()


def settings_file():
    return Path.home()/".workspace-hub-settings.json"


def init(server):
    server.lock = threading.RLock()
    server.team = None
    server.team_warning = ""
    server.team_resume = None
    server.probe = None
    server.auto_update=False
    server.auto_analysis=False
    server.local_analysis=False
    server.gpt_project=""
    server.windows_proxy=False
    server.pending=None
    server.saved_key = False
    server.key_warning = ""
    server.path_warning = ""
    server.config = dict(url=os.getenv("HUB_LLM_URL",""), model=os.getenv("HUB_LLM_MODEL",""),
                         ca=os.getenv("HUB_CA_FILE",""), token=os.getenv("HUB_LLM_KEY",""))
    if not local_hub.gateway(server.config):
        server.config.update(url="", model="", token="")


def settings(server):
    t = server.team
    return dict(firstAnalysis=bool(server.workspace and not (server.workspace/".hub-analysis-started").exists()),
                autoAnalysis=server.auto_analysis,localAnalysis=server.local_analysis,gptProject=server.gpt_project,windowsProxy=server.windows_proxy,autoUpdate=server.auto_update,project=str(server.folder),workspace=str(server.workspace or ""),
                vault=str(server.vault or ""),url=server.config["url"],model=server.config["model"],
                pathWarning=server.path_warning,ca=server.config["ca"],hasKey=bool(server.config["token"]),
                persistent=key_store.AVAILABLE,savedKey=server.saved_key,keyWarning=server.key_warning,
                team=t.origin if t else "",teamUntil=t.until if t else 0,
                teamScope=", ".join(sorted(map(str,t.peers))) if t else "",teamWarning=server.team_warning)


def configure(server, values, app, persist=True):
    folder = path(values["project"])
    vault = path(values["vault"]) if values.get("vault") else None
    workspace = path(values["workspace"],create=True)
    if server.team and workspace!=server.workspace:
        raise ValueError("stop team")
    config = {k:values.get(k,"").strip() for k in ("url","model","ca")}
    if config["ca"]:
        path(config["ca"],False)
    if (config["url"] or config["model"]) and not local_hub.gateway(config):
        raise ValueError("gateway")
    reuse = config["url"]==server.config["url"] and config["ca"]==server.config["ca"]
    config["token"] = values.get("token","") or (server.config["token"] if reuse and not values.get("clear") else "")
    workspace = local_hub.prepare(workspace,app)
    local_analysis=values.get("localAnalysis") in (True,"on")
    gpt_project=values.get("gptProject","").strip()
    if len(gpt_project)>128:
        raise ValueError("project name")
    analysis=values.get("autoAnalysis") in (True,"on")
    if analysis and not local_hub.gateway(config):
        raise TeamError("자동 분석을 켜려면 사내 게이트웨이 주소와 모델 ID를 입력해.")
    auto=values.get("autoUpdate") in (True,"on")
    proxy=values.get("windowsProxy") in (True,"on")
    saved = reuse and server.saved_key
    if persist:
        dest = settings_file()
        if any((d/".git").exists() for d in (dest.parent,*dest.parent.parents)):
            raise ValueError("settings path")
        public = dict(autoAnalysis=analysis,localAnalysis=local_analysis,gptProject=gpt_project,windowsProxy=proxy,autoUpdate=auto,project=str(folder),vault=str(vault or ""),workspace=str(workspace),
                      url=config["url"],model=config["model"],ca=config["ca"])
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
            f.write(json.dumps(public).encode())
        try:
            if values.get("clear"):
                if values.get("token"):
                    raise key_store.StoreError("키 삭제와 교체 중 하나만 선택해.")
                if key_store.AVAILABLE and server.config["url"]:
                    key_store.access(server.config,"")
                saved=False
            elif values.get("token"):
                if not config["url"]:
                    raise key_store.StoreError("키를 저장하려면 API 주소와 모델을 입력해.")
                if key_store.AVAILABLE:
                    key_store.access(config,config["token"])
                    saved=True
            elif not reuse and config["url"] and key_store.AVAILABLE:
                config["token"]=key_store.access(config)
                saved=bool(config["token"])
            os.replace(f.name,dest)
        finally:
            Path(f.name).unlink(missing_ok=True)
    elif config["url"] and key_store.AVAILABLE and not config["token"]:
        try:
            config["token"]=key_store.access(config)
            saved=bool(config["token"])
        except (key_store.StoreError,OSError,UnicodeError):
            server.key_warning="저장한 키를 불러오지 못했어. Windows 자격 증명 관리자를 확인해."
    if getattr(server,"analysis_job",None):
        server.analysis_job.stop.set()
    server.windows_proxy=proxy
    server.auto_analysis=analysis
    server.local_analysis=local_analysis
    server.gpt_project=gpt_project
    server.auto_update=auto
    server.pending=None
    server.saved_key=saved
    if persist:
        server.key_warning=""
        server.path_warning=""
    server.folder,server.vault,server.workspace,server.config = folder,vault,workspace,config
    server.ids.clear()
    return settings(server)


def restore(server, app):
    p = settings_file()
    if p.exists() and local_file(p):
        values=json.loads(p.read_text("utf8"))
        if os.getenv("HUB_LLM_URL"):
            values.update({k:server.config[k] for k in ("url","model","ca")})
        # Restore the workspace independently of optional paths from an older installation.
        server.workspace=local_hub.prepare(path(values["workspace"],create=True),app)
        missing=[]
        for field,label in (("project","OpenCode 작업 폴더"),("vault","Obsidian 보관함")):
            if field=="vault" and not values.get(field):
                continue
            try:
                path(values.get(field,""))
            except (ValueError,OSError,RuntimeError):
                missing.append(label)
                values[field]=str(server.folder) if field=="project" else ""
        if missing:
            server.path_warning=", ".join(missing)+" 경로를 다시 확인해. 기존 허브 자료 폴더는 유지했어."
        configure(server,values,app,False)


class TeamError(ValueError):
    pass


def endpoint(values):
    try:
        ip = ipaddress.IPv4Address(values["ip"].strip())
        port = int(values["port"])
        if not 1024 <= port <= 65535:
            raise ValueError()
    except (KeyError, ValueError, TypeError, AttributeError):
        raise TeamError("노트북의 IPv4와 1024~65535 사이 포트를 입력해.") from None
    def usable(addr):
        return not (addr.is_loopback or addr.is_multicast or addr.is_reserved or
                    addr.is_link_local or addr.is_unspecified or int(addr) < 2**24)
    if not usable(ip):
        raise TeamError("사용할 수 있는 노트북의 IPv4 주소를 입력해.")
    # An empty list is never a wildcard. Default to the host's /24.
    try:
        raw = values.get("peers","").replace(","," ").split()
        if not raw:
            raw = [str(ipaddress.ip_network(f"{ip}/24",strict=False))]
        peers = frozenset(ipaddress.IPv4Network(v) for v in raw)
        if len(peers)>64 or any(n.prefixlen<8 or not usable(n.network_address)
                                or not usable(n.broadcast_address) or
                                (n.prefixlen==32 and n.network_address==ip) for n in peers):
            raise ValueError()
    except (ValueError, AttributeError):
        raise TeamError("사내 IPv4 대역을 확인해. 예를 들어 10.20.0.0/16처럼 입력해.") from None
    return (str(ip),port), peers


class Shared(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name!="nt"

    def verify_request(self, request, client_address):
        return any(ipaddress.IPv4Address(client_address[0]) in n for n in self.peers)

    def get_request(self):
        sock,addr = super().get_request()
        sock.settimeout(25)
        if self.tls is None:
            return sock,addr
        return self.tls.wrap_socket(sock,server_side=True,do_handshake_on_connect=False),addr


class ProbeHandler(BaseHTTPRequestHandler):
    """Static connection receipt only. No workspace or auth routes."""
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != self.server.route or self.headers.get("Host") != self.server.host:
            self.send_error(404)
            return
        data = "연결 성공 · 업무 자료는 공유되지 않았어. 이 창을 닫아도 돼.".encode()
        self.send_response(200)
        self.send_header("Content-Type","text/plain; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Probe(Shared):
    def get_request(self):
        sock,addr = self.socket.accept()
        sock.settimeout(4)
        return sock,addr


def stop_probe(server, expected=None):
    with server.lock:
        p=server.probe
        if p is not None and (expected is None or p is expected):
            p.timer.cancel()
            p.shutdown()
            p.server_close()
            server.probe=None


def probe(server, values):
    if values.get("stop"):
        stop_probe(server)
        return {}
    if server.team:
        raise TeamError("팀 공유 중에는 연결 시험을 시작할 수 없어.")
    addr, peers = endpoint(values)
    stop_probe(server)
    try:
        p=Probe(addr,ProbeHandler)
    except OSError:
        raise TeamError("테스트를 시작하지 못했어. 이 PC의 고정 IP와 포트 사용 여부를 확인해.") from None
    p.peers=peers
    p.host="%s:%d" % addr
    p.route="/test/"+secrets.token_hex(12)
    p.timer=threading.Timer(180,stop_probe,args=(server,p))
    p.timer.daemon=True
    server.probe=p
    threading.Thread(target=p.serve_forever,args=(0.1,),daemon=True).start()
    p.timer.start()
    return dict(url="http://"+p.host+p.route,scope=", ".join(sorted(map(str, peers))))


def stop_team(server, expected=None):
    with server.lock:
        t=server.team
        if t is None or (expected is not None and t is not expected):
            return
        server.team=None
        if t.timer is not None:
            t.timer.cancel()
        t.password=secrets.token_urlsafe(32)
        t.shutdown()
        t.server_close()


def team(server, values, handler, resume=None):
    if values.get("stop"):
        stop_probe(server)
        stop_team(server)
        return {}
    if server.team:
        raise TeamError("기존 팀 공유를 먼저 중지해.")
    (ip,port), peers = endpoint(values)
    protocol=values.get("protocol","https")
    minutes=0
    if protocol=="http":
        if str(values.get("minutes","30")) not in ("30","120","0"):
            raise TeamError("공유 시간을 확인해.")
        minutes=int(values.get("minutes",30))
        if values.get("preview") is True:
            return dict(scope=", ".join(sorted(map(str,peers))),team=f"http://{ip}:{port}")
        if values.get("acknowledge") is not True:
            raise TeamError("HTTP 공유 시 전송되는 정보를 확인해.")
        tls=None
    elif protocol=="https":
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version=ssl.TLSVersion.TLSv1_2
        try:
            cert,key=path(values["cert"],False),path(values["key"],False)
            tls.load_cert_chain(cert,key,password=lambda:"")
        except (ValueError, KeyError, OSError):
            raise TeamError("서버 인증서와 일치하는 개인 키의 PEM 파일 경로를 확인해.") from None
    else:
        raise TeamError("HTTP 또는 HTTPS를 선택해.")
    stop_probe(server)
    try:
        t=Shared((ip,port),handler)
    except OSError:
        raise TeamError("노트북에 할당된 IP인지, 포트가 이미 사용 중인지 확인해.") from None
    t.peers=peers
    t.tls,t.owner,t.lock=tls,server,server.lock
    t.host=f"{ip}:{port}"
    t.origin=protocol+"://"+t.host
    t.password=resume["password"] if tls and resume else secrets.token_urlsafe(24) if tls else None
    t.key=resume["key"] if resume else secrets.token_urlsafe(32)
    t.workspace=server.workspace
    t.cert=str(cert) if tls else ""
    t.private_key=str(key) if tls else ""
    t.until=resume["until"] if resume else int(time.time()*1000)+minutes*60000 if minutes else 0
    t.timer=None
    server.team=t
    server.team_warning=""
    threading.Thread(target=t.serve_forever,args=(0.1,),daemon=True).start()
    if t.until:
        seconds=max(0,(t.until-int(time.time()*1000))/1000) if resume else minutes*60
        t.timer=threading.Timer(seconds,stop_team,args=(server,t))
        t.timer.daemon=True
        t.timer.start()
    response=dict(team=t.origin,until=t.until,scope=", ".join(sorted(map(str, peers))))
    if tls:
        response["password"]=t.password
    return response


def capture_team(server):
    """Snapshot only a currently active, expressly started session for a code restart."""
    with server.lock:
        t=server.team
        now=int(time.time()*1000)
        if not t or (t.until and t.until<=now):
            return None
        ip,port=t.host.rsplit(":",1)
        return dict(ip=ip,port=int(port),peers=",".join(sorted(map(str,t.peers))),
                    protocol="https" if t.tls else "http",minutes=0,acknowledge=True,
                    cert=t.cert,key_path=t.private_key,password=t.password,key=t.key,
                    until=t.until,workspace=str(t.workspace),captured=now)


def resume_team(server,snapshot,handler):
    if not snapshot:return False
    now=int(time.time()*1000)
    try:
        if (str(server.workspace)!=snapshot["workspace"] or not 0<=now-snapshot["captured"]<=300000 or
            type(snapshot["until"]) is not int or (snapshot["until"] and snapshot["until"]<=now)):
            return False
        if not isinstance(snapshot["key"],str) or not snapshot["key"]:
            raise ValueError()
        if snapshot["protocol"]=="https" and (not isinstance(snapshot["password"],str) or not snapshot["password"]):
            raise ValueError()
        values=dict(ip=snapshot["ip"],port=snapshot["port"],peers=snapshot["peers"],protocol=snapshot["protocol"],
                    minutes=0,acknowledge=True,cert=snapshot["cert"],key=snapshot["key_path"])
        # The old listener is closed before restart. Retry briefly if the OS has not released the port.
        for attempt in range(3):
            try:
                if snapshot["until"] and snapshot["until"]<=int(time.time()*1000):return False
                team(server,values,handler,resume=snapshot)
                return True
            except TeamError:
                if attempt<2:time.sleep(0.4)
                else:raise
    except (ValueError,KeyError,TypeError,AttributeError,OSError):
        server.team_warning="팀 공유 자동 재연결 실패 · 고정 IP와 포트를 확인해."
        return False


def authorized(handler):
    t=handler.server
    if not hasattr(t,"owner"):
        return True
    if t.owner.team is not t or (t.until and time.time()*1000>=t.until):
        handler.send_error(403)
        return False
    if t.tls is None:
        return True
    auth=b"Basic "+base64.b64encode(("team:"+t.password).encode())
    if secrets.compare_digest(auth,handler.headers.get("Authorization","").encode()):
        return True
    handler.send_response(401)
    handler.send_header("WWW-Authenticate",'Basic realm="Workspace Hub"')
    handler.end_headers()
    return False
