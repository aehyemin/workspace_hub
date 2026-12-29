"""Host-only updater for one public repository or manually confirmed offline ZIPs."""
import hashlib
import http.client
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import urllib.request
import urllib.error
import ssl
import socket
from urllib.parse import urlsplit
from zipfile import ZipFile, BadZipFile
from notes import local_file

FILES = ("index.html","reader.js","hub.py","handoff.py","local_hub.py","notes.py",
         "connections.py","key_store.py","updater.py","run.bat","index.md",
         "test_hub.py","test_sharing.py","test_workspace.py","test_ui.cjs","test_update.py",
         ".agent/index.md",".agent/review.json")
META = "release.json"
MAX = 12*1024*1024
REPO_MAX = 64*1024*1024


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
    if raw.lstrip()[:1]==b"<":
        raise ValueError("html")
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


def diagnostic(error, stage):
    """Only return fixed labels and numeric status codes, never URLs or headers."""
    if stage=="download":
        if isinstance(error,urllib.error.HTTPError):
            code=error.code
            return f"HTTP {code} · "+{
                401:"GitHub 인증 필요",403:"다운로드 접근 거부",
                404:"배포 주소를 찾지 못함",407:"사내 프록시 인증 필요",
                429:"요청 한도 초과 · 잠시 후 다시 확인"
            }.get(code,"GitHub 다운로드 실패")
        reason=getattr(error,"reason",error)
        if isinstance(reason,ssl.SSLCertVerificationError):
            return "TLS_CERT · 서버 인증서 검증 실패 · 사내 신뢰 인증서 설정 확인"
        if isinstance(reason,ssl.SSLError):
            return "TLS · HTTPS 연결 실패"
        if isinstance(reason,socket.gaierror):
            return "DNS · GitHub 다운로드 서버 이름을 찾지 못함"
        if isinstance(reason,(TimeoutError,socket.timeout)):
            return "TIMEOUT · 다운로드 시간 초과"
        if isinstance(reason,ConnectionResetError):
            return "RESET · 다운로드 중 연결 끊김"
        if isinstance(reason,ConnectionRefusedError):
            return "REFUSED · 다운로드 연결 거부"
        # CONNECT failures often arrive wrapped in URLError(OSError(...)).
        # A proxy may omit or localize the reason phrase.
        tunnel=re.search(r"(?i)\btunnel connection failed:\s*([45]\d{2})\b",str(reason))
        if (tunnel and tunnel[1]=="407") or re.search(
                r"(?i)\b407(?:\s*(?:proxy\s*)?authentication\s*required|\s*$)",str(reason)):
            return "HTTP 407 · 사내 프록시 인증 필요"
        if tunnel:
            return f"PROXY HTTP {tunnel[1]} · 프록시에서 GitHub 연결을 거부했어."
        if isinstance(reason,http.client.IncompleteRead):
            return "INCOMPLETE · ZIP 전송이 끝나기 전에 연결이 끊겼어."
        if isinstance(reason,http.client.BadStatusLine):
            return "HTTP_REPLY · GitHub 또는 프록시 응답 형식을 확인해."
        if isinstance(reason,PermissionError):
            return "ACCESS · 다운로드 실행 권한과 사내망 정책을 확인해."
        specific={
            "system proxy":"PROXY_NONE · Windows가 이 주소에 사용할 프록시를 지정하지 않았어.",
            "windows proxy":"WINDOWS · Windows 호스트에서만 통합 인증을 사용할 수 있어.",
            "powershell":"POWERSHELL · Windows PowerShell 실행 권한이나 정책을 확인해.",
            "windows tls":"TLS · 사내 인증서 또는 보안 연결 설정을 확인해.",
            "proxy request":"PROXY · Windows 프록시 연결 실패 · 사내망 설정을 확인해."
        }
        if str(reason) in specific:
            return specific[str(reason)]
        if str(reason)=="redirect":
            return "REDIRECT · 허용된 GitHub ZIP 주소 외의 경로로 이동 요청"
        if str(reason)=="ZIP too large":
            return "SIZE · ZIP 용량 제한 초과"
        number=getattr(reason,"winerror",None) or getattr(reason,"errno",None)
        hint={10051:"네트워크에 연결할 수 없어.",10065:"대상 서버에 연결할 경로가 없어.",
              10053:"전송 중 연결이 중단됐어.",10054:"상대 서버가 연결을 끊었어.",
              10060:"연결 시간이 초과됐어.",10061:"서버에서 연결을 거부했어.",
              11001:"서버 이름을 찾지 못했어."}.get(number,"사내망과 프록시 설정을 확인해.")
        label=type(reason).__name__ if isinstance(reason,Exception) else "NETWORK"
        code=str(number) if isinstance(number,int) else ""
        return "NETWORK · "+" ".join(filter(None,[label,code]))+" · "+hint
    if isinstance(error,SyntaxError):
        return "PYTHON · 배포 코드와 현재 Python 버전 확인 필요"
    if isinstance(error,KeyError):
        return "MISSING · 배포 ZIP의 필수 파일 누락"
    if isinstance(error,BadZipFile):
        return "ZIP · ZIP 형식 또는 파일 손상 확인"
    if isinstance(error,json.JSONDecodeError):
        return "MANIFEST · release.json 형식 오류"
    return {
        "html":"HTML · ZIP 대신 웹페이지가 도착함 · 로그인이나 접근 안내 확인",
        "entries":"ENTRIES · ZIP 파일 수 초과 또는 이름 중복",
        "root":"ROOT · Workspace Hub 배포용 release.json을 찾지 못함",
        "size":"SIZE · 압축 해제 용량 초과",
        "path":"PATH · 허용되지 않은 ZIP 항목",
        "release":"RELEASE · 배포 정보나 파일 목록 불일치",
        "digest":"HASH · 파일 내용이 배포 목록과 일치하지 않음",
        "archive":"FILE · 파일 종류 또는 ZIP 크기 확인"
    }.get(str(error),"ZIP · 배포 ZIP 검사 실패")


def scan(app,workspace):
    current=snapshot(app)
    installed=manifest(current[META])
    folder=workspace/"Updates"
    if not local_file(folder) or not folder.is_dir() or not local_file(workspace):
        raise ValueError("folder")
    best=None
    info=dict(build=installed["build"],folder=str(folder),skipped=0,localErrors=[],localBuild=0)
    candidates=sorted(folder.glob("workspace_hub*.zip"),key=lambda p:p.name)
    if len(candidates)>40:
        raise ValueError("too many")
    for path in candidates:
        try:
            if not local_file(path) or not path.is_file() or path.stat().st_size>MAX:
                raise ValueError("archive")
            raw=path.read_bytes()
            meta,data=unpack(raw)
            info["localBuild"]=max(info["localBuild"],meta["build"])
            if meta["build"]<=info.get("next",info["build"]):
                continue
            changed=[n for n in FILES if data[n]!=current[n]]
            local=[n for n in FILES if sha(current[n])!=installed["sha256"][n]]
            stamp=sha(raw+b"".join(hashlib.sha256(v).digest() for v in current.values()))
            info.update(next=meta["build"],file=path.name,changed=changed,
                        modified=local,stamp=stamp,digest=sha(raw))
            best=data
        except (BadZipFile,ValueError,KeyError,TypeError,RuntimeError,AttributeError,OverflowError,
                OSError,SyntaxError,RecursionError,EOFError) as error:
            info["localErrors"].append(diagnostic(error,"zip"))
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


# Windows PowerShell uses .NET Framework's current-user Internet Options.
# Credentials belong only to the selected system proxy, never the origin.
WINDOWS_DOWNLOAD = r"""
$ErrorActionPreference = 'Stop'
try {
    $url = [Uri]'https://github.com/aehyemin/workspace_hub/archive/refs/heads/main.zip'
    $expected = 'https://codeload.github.com/aehyemin/workspace_hub/zip/refs/heads/main'
    $systemProxy = [System.Net.WebRequest]::GetSystemWebProxy()
    for ($step = 0; $step -lt 2; $step++) {
        $endpoint = $systemProxy.GetProxy($url)
        if (!$endpoint -or $endpoint -eq $url -or $endpoint.Scheme -notin @('http','https')) { exit 21 }
        $proxy = [System.Net.WebProxy]::new($endpoint)
        $proxy.Credentials = [System.Net.CredentialCache]::DefaultNetworkCredentials
        $req = [System.Net.WebRequest]::CreateHttp($url)
        $req.Proxy = $proxy
        $req.AllowAutoRedirect = $false
        $req.Timeout = 14000
        $req.ReadWriteTimeout = 14000
        $req.UserAgent = 'WorkspaceHub-Update'
        $response = $req.GetResponse()
        try {
            $status = [int]$response.StatusCode
            if ($status -in @(301,302,303,307,308)) {
                if ($step -ne 0 -or $response.Headers['Location'] -ne $expected) { exit 22 }
                $url = [Uri]$expected
                continue
            }
            if ($status -ne 200) { exit $status }
            $stream = $response.GetResponseStream()
            $outStream = [Console]::OpenStandardOutput()
            $buffer = New-Object byte[] 65536
            $total = 0
            while (($n = $stream.Read($buffer,0,$buffer.Length)) -gt 0) {
                $total += $n
                if ($total -gt 12582912) { exit 23 }
                $outStream.Write($buffer,0,$n)
            }
            $outStream.Flush()
            exit 0
        } finally { $response.Close() }
    }
} catch {
    $ex = $_.Exception
    while ($ex) {
        if ($ex -is [System.Net.WebException]) {
            if ($ex.Response) { exit ([int]$ex.Response.StatusCode) }
            if ($ex.Status -eq 'Timeout') { exit 24 }
            if ($ex.Status -in @('TrustFailure','SecureChannelFailure')) { exit 25 }
            if ($ex.Status -in @('NameResolutionFailure','ProxyNameResolutionFailure')) { exit 26 }
        }
        if ($ex.Message -match '\b407\b') { exit 407 }
        $ex = $ex.InnerException
    }
    exit 27
}
"""


def repo_url(repo,branch):
    if (not re.fullmatch(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}", repo)
            or repo.split("/")[1] in (".","..")
            or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*",branch)
            or len(branch)>200 or any(s in (".","..") for s in branch.split("/"))):
        raise ValueError("repo")
    return "https://codeload.github.com/"+repo+"/zip/refs/heads/"+branch


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        raise ValueError("redirect")


def repo_download(repo,branch,proxy):
    url=repo_url(repo,branch)
    if proxy:
        return windows_download(url)
    with urllib.request.build_opener(NoRedirect()).open(url,timeout=30) as response:
        raw=response.read(REPO_MAX+1)
    if len(raw)>REPO_MAX:
        raise ValueError("ZIP too large")
    return raw


def public_commit(server, repo, sha, branch=None):
    """Best effort only. Never infer a commit time from the ZIP download time."""
    from datetime import datetime
    import time
    if not branch and not re.fullmatch(r"[a-fA-F0-9]{40}",sha):
        return {}
    repo_url(repo,branch or "main")
    cache=server.__dict__.setdefault("commit_cache",{})
    key=(repo,sha,branch)
    if key in cache and not branch:
        stamp,meta=cache[key]
        if meta or time.monotonic()-stamp<300:
            return meta
    from urllib.parse import quote
    suffix="commits?per_page=1&sha="+quote(branch,safe="") if branch else "git/commits/"+sha
    url="https://api.github.com/repos/"+repo+"/"+suffix
    meta={}
    try:
        if server.windows_proxy:
            raw=windows_download(url)
        else:
            request=urllib.request.Request(url,headers={"User-Agent":"WorkspaceHub"})
            with urllib.request.build_opener(NoRedirect()).open(request,timeout=5) as response:
                raw=response.read(512*1024+1)
        obj=json.loads(raw)
        if branch:
            if not obj or not re.fullmatch(r"[a-fA-F0-9]{40}",obj[0]["sha"]):
                return {}
            sha=obj[0]["sha"]
            obj=dict(obj[0]["commit"],sha=sha)
        if obj["sha"].lower()!=sha.lower():
            return {}
        dt=datetime.fromisoformat(obj["committer"]["date"].replace("Z","+00:00"))
        if dt.tzinfo:
            meta=dict(committedAt=int(dt.timestamp()*1000),subject=(obj.get("message") or "").split("\n")[0].strip()[:160])
            if branch:
                meta["commit"]=sha
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,http.client.HTTPException):
        pass
    if len(cache)>=256:
        cache.pop(next(iter(cache)))
    if not branch:
        cache[key]=(time.monotonic(),meta)
    return meta


def windows_download(archive=None):
    import subprocess
    if os.name!="nt":
        raise ValueError("windows proxy")
    exe=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    limit=REPO_MAX if archive and archive.startswith("https://codeload.github.com/") else MAX
    script=WINDOWS_DOWNLOAD.replace("12582912",str(limit))
    if archive:
        # Only validated GitHub API and codeload URLs, never interpolate user input into PowerShell.
        script=script.replace("[Uri]'"+URL+"'", "[Uri]$env:HUB_ARCHIVE_URL").replace("$step -ne 0","$true")
    try:
        result=subprocess.run([str(exe),"-NoProfile","-NonInteractive","-Command",script],
                              env={**os.environ,"HUB_ARCHIVE_URL":archive or ""},
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              timeout=100 if limit==REPO_MAX else 40,creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise TimeoutError() from None
    except OSError:
        raise ValueError("powershell") from None
    return windows_result(result.returncode,result.stdout,limit)


def windows_result(code,raw,limit=MAX):
    if 400<=code<600:
        raise urllib.error.HTTPError(URL,code,"HTTP",{},None)
    if code==24:
        raise TimeoutError()
    if code==26:
        raise socket.gaierror()
    if code==23 or len(raw)>limit:
        raise ValueError("ZIP too large")
    if code:
        raise ValueError({21:"system proxy",22:"redirect",25:"windows tls",
                          27:"proxy request"}.get(code,"powershell"))
    return raw


def download():
    opener=urllib.request.build_opener(GitHubRedirect())
    with opener.open(URL,timeout=12) as response:
        raw=response.read(MAX+1)
    if len(raw)>MAX:
        raise ValueError("ZIP too large")
    return raw


def download_error(error,proxy):
    message=diagnostic(error,"download")
    if message.startswith("HTTP 407"):
        message+=(" · Windows 로그인 인증도 거부됨. 사내 IT에 프록시 인증 방식 확인"
                  if proxy else " · 회사에서 관리하는 프록시라면 설정에서 Windows 프록시 인증을 켜고 저장해.")
    return message


def check(server,app,online):
    server.pending=None
    info,current,data=scan(app,server.workspace)
    info.update(sharing=bool(server.team),online=False)
    if online:
        stage="download"
        try:
            raw=windows_download() if getattr(server,"windows_proxy",False) else download()
            stage="zip"
            meta,package=unpack(raw)
            info["connected"]=True
            if meta["build"]>info["build"] and meta["build"]>=info.get("next",0):
                installed=manifest(current[META])
                info.update(online=True,next=meta["build"],file="aehyemin/workspace_hub · main",
                    changed=[n for n in FILES if current[n]!=package[n]],
                    modified=[n for n in FILES if sha(current[n])!=installed["sha256"][n]],
                    stamp=secrets.token_hex(32),digest=sha(raw))
                server.pending=(info,current,package)
        except Exception as error:
            message=(download_error(error,getattr(server,"windows_proxy",False))
                     if stage=="download" else diagnostic(error,stage))
            info.update(connected=False,diagnostic=message)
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


def commit_files(repo,sha,proxy,folder):
    """Return bounded, filtered evidence for one public revision, never a branch diff."""
    import notes
    repo_url(repo,"main")
    if not re.fullmatch(r"[a-fA-F0-9]{40}",sha):
        raise ValueError("commit")
    url="https://api.github.com/repos/"+repo+"/commits/"+sha
    if proxy:
        raw=windows_download(url)
    else:
        request=urllib.request.Request(url,headers={"User-Agent":"WorkspaceHub"})
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=7) as response:
            raw=response.read(2*1024*1024+1)
    obj=json.loads(raw)
    if obj["sha"].lower()!=sha.lower():
        raise ValueError("commit")
    files=[]
    budget=18000
    for item in obj.get("files",[]):
        path=item["filename"]
        if folder and not path.startswith(folder+"/"):
            continue
        parts=path.lower().split("/")
        name=parts[-1]
        if len(path)>500 or notes._PRIVATE.search(path) or any(k.startswith(".") or k in notes._SKIP for k in parts):
            continue
        record={"path":path,"status":item.get("status","")}
        patch=item.get("patch") or ""
        if (budget and patch and "PRIVATE KEY-----" not in patch and not name.endswith((".min.js",".min.css"))
                and (name.rsplit(".",1)[-1] in notes._CODE or name in ("dockerfile","makefile"))):
            safe="\n".join("[보안 정보 제외]" if notes._PRIVATE.search(line) else line for line in patch.splitlines())
            record["excerpt"]=safe[:min(6000,budget)]
            budget-=len(record["excerpt"])
        files.append(record)
        if len(files)>=40:
            break
    return files
