"""Host-only updater for one public repository or manually confirmed offline ZIPs."""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import urllib.request
from urllib.parse import urlsplit
from zipfile import ZipFile, BadZipFile
from notes import local_file

FILES = ("index.html","reader.js","hub.py","handoff.py","local_hub.py","notes.py",
         "connections.py","key_store.py","updater.py","run.bat","index.md",
         "test_hub.py","test_sharing.py","test_workspace.py","test_ui.cjs","test_update.py",
         ".agent/index.md",".agent/review.json")
META = "release.json"
MAX = 12*1024*1024


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest(raw):
    meta = json.loads(raw)
    if (meta.get("repository")!="aehyemin/workspace_hub" or type(meta.get("build")) is not int
            or not 0<meta["build"]<10**14 or not isinstance(meta.get("sha256"),dict)
            or set(meta["sha256"])!=set(FILES)):
        raise ValueError("release")
    return meta


def unpack(raw):
    with ZipFile(BytesIO(raw)) as z:
        entries=z.infolist()
        if len(entries)>300 or len(set(z.namelist()))!=len(entries):
            raise ValueError("entries")
        roots=[n[:-len(META)] for n in z.namelist()
               if re.fullmatch(r"(?:workspace_hub-[\w.-]+/)?release\.json",n)]
        if len(roots)!=1:
            raise ValueError("root")
        root=roots[0]
        if sum(f.file_size for f in entries)>MAX:
            raise ValueError("size")
        for info in entries:
            if (not info.filename.startswith(root) or (not info.is_dir() and
                    info.filename[len(root):] not in (*FILES,META)) or
                    info.flag_bits&1 or (info.external_attr>>16)&0o170000==0o120000):
                raise ValueError("path")
        data={n:z.read(root+n) for n in (*FILES,META)}
        meta=manifest(data[META])
        for name in FILES:
            if sha(data[name])!=meta["sha256"][name]:
                raise ValueError("digest")
            if name.endswith(".py"):
                compile(data[name],name,"exec")
        return meta,data


def snapshot(app):
    result={}
    for n in (*FILES,META):
        p=app/n
        if (not local_file(p.parent) or not local_file(p) or not p.is_file()
                or p.stat().st_size>MAX or not p.resolve().is_relative_to(app)):
            raise ValueError("installed file")
        result[n]=p.read_bytes()
    return result


def scan(app,workspace):
    current=snapshot(app)
    installed=manifest(current[META])
    folder=workspace/"Updates"
    if not local_file(folder) or not folder.is_dir() or not local_file(workspace):
        raise ValueError("folder")
    best=None
    info=dict(build=installed["build"],folder=str(folder),skipped=0)
    candidates=sorted(folder.glob("workspace_hub*.zip"),key=lambda p:p.name)
    if len(candidates)>40:
        raise ValueError("too many")
    for path in candidates:
        try:
            if not local_file(path) or not path.is_file() or path.stat().st_size>MAX:
                raise ValueError("archive")
            raw=path.read_bytes()
            meta,data=unpack(raw)
            if meta["build"]<=info.get("next",info["build"]):
                continue
            changed=[n for n in FILES if data[n]!=current[n]]
            local=[n for n in FILES if sha(current[n])!=installed["sha256"][n]]
            stamp=sha(raw+b"".join(hashlib.sha256(v).digest() for v in current.values()))
            info.update(next=meta["build"],file=path.name,changed=changed,
                        modified=local,stamp=stamp,digest=sha(raw))
            best=data
        except (BadZipFile,ValueError,KeyError,TypeError,RuntimeError,AttributeError,OverflowError,
                OSError,SyntaxError,RecursionError,EOFError):
            info["skipped"]+=1
    return info,current,best


def replace(path,raw):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(raw)
    try:
        os.replace(f.name,path)
    finally:
        Path(f.name).unlink(missing_ok=True)


URL = "https://github.com/aehyemin/workspace_hub/archive/refs/heads/main.zip"


class GitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest=urlsplit(newurl)
        if (dest.scheme!="https" or dest.netloc!="codeload.github.com" or
                not dest.path.startswith("/aehyemin/workspace_hub/zip/")):
            raise ValueError("redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def download():
    opener=urllib.request.build_opener(GitHubRedirect())
    with opener.open(URL,timeout=12) as response:
        raw=response.read(MAX+1)
    if len(raw)>MAX:
        raise ValueError("ZIP too large")
    return raw


def check(server,app,online):
    server.pending=None
    info,current,data=scan(app,server.workspace)
    info.update(sharing=bool(server.team),online=False)
    if online:
        try:
            raw=download()
            meta,package=unpack(raw)
            info["connected"]=True
            if meta["build"]>info["build"] and meta["build"]>=info.get("next",0):
                installed=manifest(current[META])
                info.update(online=True,next=meta["build"],file="aehyemin/workspace_hub · main",
                    changed=[n for n in FILES if current[n]!=package[n]],
                    modified=[n for n in FILES if sha(current[n])!=installed["sha256"][n]],
                    stamp=secrets.token_hex(32),digest=sha(raw))
                server.pending=(info,current,package)
        except Exception:
            info["connected"]=False
    return info


def install(app,workspace,stamp,server=None):
    pending=getattr(server,"pending",None)
    if pending and stamp==pending[0]["stamp"]:
        info,current,data=pending
        server.pending=None
        if current!=snapshot(app):
            raise ValueError("changed")
    else:
        info,current,data=scan(app,workspace)
    if not data or info["stamp"]!=stamp:
        raise ValueError("stale")
    backup=workspace/".hub-backups"
    backup.mkdir(exist_ok=True)
    if not local_file(backup):
        raise ValueError("backup")
    dest=backup/("build-"+str(info["build"])+"-"+secrets.token_hex(5))
    dest.mkdir()
    (dest/".agent").mkdir()
    for name,raw in current.items():
        (dest/name).write_bytes(raw)
    changed=[]
    try:
        for name,raw in data.items():
            if current[name]!=raw:
                replace(app/name,raw)
                changed.append(name)
        if snapshot(app)!=data:
            raise ValueError("check")
    except Exception:
        for name in reversed(changed):
            replace(app/name,current[name])
        raise
    return {"backup":str(dest),"build":info["next"]}


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--build",required=True,type=int)
    build=parser.parse_args().build
    app=Path(__file__).resolve().parent
    previous=manifest((app/META).read_bytes())["build"] if (app/META).exists() else 0
    if not previous<build<10**14:
        parser.error("Choose a higher build number under 14 digits.")
    result={"repository":"aehyemin/workspace_hub","build":build,
            "sha256":{n:sha((app/n).read_bytes()) for n in FILES}}
    (app/META).write_bytes((json.dumps(result,indent=2)+"\n").encode())
