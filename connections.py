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
from http.server import ThreadingHTTPServer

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
    server.auto_update=False
    server.windows_proxy=False
    server.pending=None
    server.saved_key = False
    server.key_warning = ""
    server.config = dict(url=os.getenv("HUB_LLM_URL",""), model=os.getenv("HUB_LLM_MODEL",""),
                         ca=os.getenv("HUB_CA_FILE",""), token=os.getenv("HUB_LLM_KEY",""))
    if not local_hub.gateway(server.config):
        server.config.update(url="", model="", token="")


def settings(server):
    t = server.team
    return dict(windowsProxy=server.windows_proxy,autoUpdate=server.auto_update,project=str(server.folder),workspace=str(server.workspace or ""),
                vault=str(server.vault or ""),url=server.config["url"],model=server.config["model"],
                ca=server.config["ca"],hasKey=bool(server.config["token"]),
                persistent=key_store.AVAILABLE,savedKey=server.saved_key,keyWarning=server.key_warning,
                team=t.origin if t else "")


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
    auto=values.get("autoUpdate") in (True,"on")
    proxy=values.get("windowsProxy") in (True,"on")
    saved = reuse and server.saved_key
    if persist:
        dest = settings_file()
        if any((d/".git").exists() for d in (dest.parent,*dest.parent.parents)):
            raise ValueError("settings path")
        public = dict(windowsProxy=proxy,autoUpdate=auto,project=str(folder),vault=str(vault or ""),workspace=str(workspace),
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
    server.windows_proxy=proxy
    server.auto_update=auto
    server.pending=None
    server.saved_key=saved
    if persist:
        server.key_warning=""
    server.folder,server.vault,server.workspace,server.config = folder,vault,workspace,config
    server.ids.clear()
    return settings(server)


def restore(server, app):
    p = settings_file()
    if p.exists() and local_file(p):
        values=json.loads(p.read_text("utf8"))
        if os.getenv("HUB_LLM_URL"):
            values.update({k:server.config[k] for k in ("url","model","ca")})
        configure(server,values,app,False)


class Shared(ThreadingHTTPServer):
    daemon_threads = True

    def get_request(self):
        sock,addr = super().get_request()
        sock.settimeout(25)
        return self.tls.wrap_socket(sock,server_side=True,do_handshake_on_connect=False),addr


def team(server, values, handler):
    if values.get("stop"):
        if server.team:
            t,server.team = server.team,None
            t.password = secrets.token_urlsafe(32)
            t.shutdown()
            t.server_close()
        return {}
    if server.team:
        raise ValueError("already running")
    ip = ipaddress.IPv4Address(values["ip"].strip())
    if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        raise ValueError("private address")
    port = int(values["port"])
    if not 1024<=port<=65535:
        raise ValueError("port")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(path(values["cert"],False),path(values["key"],False),password=lambda:"")
    t=Shared((str(ip),port),handler)
    t.tls,t.owner,t.lock=tls,server,server.lock
    t.host=f"{ip}:{port}"
    t.origin="https://"+t.host
    t.password=secrets.token_urlsafe(24)
    t.key=secrets.token_urlsafe(32)
    t.workspace=server.workspace
    server.team=t
    threading.Thread(target=t.serve_forever,daemon=True).start()
    return dict(team=t.origin,password=t.password)


def authorized(handler):
    t=handler.server
    if not hasattr(t,"owner"):
        return True
    auth=b"Basic "+base64.b64encode(("team:"+t.password).encode())
    if t.owner.team is t and secrets.compare_digest(auth,handler.headers.get("Authorization","").encode()):
        return True
    handler.send_response(401)
    handler.send_header("WWW-Authenticate",'Basic realm="Workspace Hub"')
    handler.end_headers()
    return False
