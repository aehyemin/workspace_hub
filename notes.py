"""Read-only inputs for Workspace Hub. No network access."""
from datetime import date, timedelta
from pathlib import Path
import json
import hashlib
import os
import re
import stat
from urllib.parse import unquote
from zipfile import ZipFile, BadZipFile


def day(name):
    if re.fullmatch(r"\d{4}-\d\d-\d\d", name):
        try:
            return date.fromisoformat(name)
        except ValueError:
            pass
    return None


def deadline(line, base):
    literal = re.search(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)", line)
    if literal:
        return day(literal.group())
    if base:
        match = re.search(r"(?<![가-힣])(오늘|내일|모레)", line)
        if match:
            try:
                return base + timedelta(days=("오늘", "내일", "모레").index(match.group()))
            except OverflowError:
                return None


def parse(path, raw):
    base = day(Path(path).stem)
    sections, images = [], []
    section = None
    title = "미분류"
    fence = None
    for n, line in enumerate(raw.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        if s.startswith(("```", "~~~")):
            fence = None if fence == s[:3] else fence or s[:3]
            continue
        if fence:
            continue
        h = re.match(r"^#{1,6}\s+(.+)", s)
        if h:
            section = None
            title = h[1].strip()
            continue
        tag = re.search(r"(?:^|\s)#([\w/-]+)", s)
        project = tag[1] if tag else title
        if section is None or section["title"] != project:
            section = dict(title=project, line=n, lines=[], tasks=[])
            sections.append(section)
        section["lines"].append(line)
        images.extend(re.findall(r"!\[\[([^\]|]+)(?:\|[^\]]*)?\]\]|!\[[^\]]*\]\(([^)]+)\)", s))
        if re.match(r"^[-*+]\s+\[[xX]\]", s) or re.search(r"(처리|작업|확인|검증)\s*완료$", s):
            continue
        if re.search(r"^[-*+]\s+\[ \]|\bTODO\b|해야|까지|필요|예정|하기[.!]?$", s, re.I):
            due = deadline(s, base)
            section["tasks"].append(dict(text=s, due=due.isoformat() if due else None, line=n))
    for part in sections:
        part["text"] = "\n".join(part.pop("lines"))
    return dict(path=path, date=base.isoformat() if base else None, sections=sections,
                images=[unquote(a or b) for a,b in images])


def local_file(p):
    attrs = p.lstat()
    return not stat.S_ISLNK(attrs.st_mode) and not (
        getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def scan(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or root == root.parent:
        raise ValueError("Choose a vault directory")
    notes, skipped, assets = [], [], {}
    def error(exc):
        skipped.append(Path(exc.filename).name if exc.filename else "폴더")
    for folder, dirs, names in os.walk(root, onerror=error):
        p = Path(folder)
        for name in dirs[:]:
            try:
                if not name.startswith(".") and local_file(p / name):
                    continue
            except OSError:
                skipped.append(name)
            dirs.remove(name)
        attachments = "_attachments" in p.relative_to(root).parts
        for name in names:
            f = p / name
            rel = f.relative_to(root).as_posix()
            try:
                if name.startswith(".") or not local_file(f) or not f.is_file() or not f.resolve().is_relative_to(root):
                    continue
                if attachments:
                    if f.suffix.lower() in (".png",".jpg",".jpeg",".gif",".webp",".bmp"):
                        assets.setdefault(name, []).append(rel)
                elif f.suffix.lower() == ".md":
                    notes.append(parse(rel, f.read_text(encoding="utf-8-sig")))
            except (OSError, UnicodeError):
                skipped.append(rel)
    for note in notes:
        refs = []
        for ref in note["images"]:
            choices = assets.get(ref.split("/")[-1], [])
            refs.append(ref if ref not in choices and len(choices)!=1 else (ref if ref in choices else choices[0]))
        note["images"] = refs
    notes.sort(key=lambda x:x["date"] or "", reverse=True)
    return dict(notes=notes, skipped=skipped)


def review_zip(data):
    from io import BytesIO
    try:
        with ZipFile(BytesIO(data)) as z:
            entries = [f for f in z.infolist() if re.fullmatch(
                r"(?:[^/]+/)?\.agent/(context|review|tasks)\.json", f.filename)]
            if not entries or sum(f.file_size for f in entries) > 4_000_000:
                raise ValueError("Missing or oversized GPT record")
            budget = 32 * 1024 * 1024
            result = []
            for entry in entries:
                data = json.loads(z.read(entry).decode("utf-8-sig"))
                prefix = entry.filename.split(".agent/")[0]
                queue = data[:] if isinstance(data,list) else [data]
                for record in queue:
                    if not isinstance(record,dict):
                        continue
                    if isinstance(record.get("tasks"),list):
                        queue.extend(record["tasks"])
                    hashes = dict(record["sha256"]) if isinstance(record.get("sha256"),dict) else {}
                    for item in record.get("artifacts") or []:
                        if isinstance(item,dict) and isinstance(item.get("path"),str) and item.get("sha256"):
                            hashes[item["path"]] = item["sha256"]
                    checks = {}
                    for name, expected in hashes.items():
                        try:
                            f = z.getinfo(prefix+name)
                        except KeyError:
                            checks[name]="missing"
                            continue
                        if f.file_size > budget:
                            checks[name]="unchecked"
                            continue
                        budget -= f.file_size
                        checks[name]="match" if hashlib.sha256(z.read(f)).hexdigest()==expected else "mismatch"
                    record["zip_checks"]=checks
                result.append(data)
            return result
    except (BadZipFile, RuntimeError, OSError) as exc:
        raise ValueError("Invalid archive") from exc


def snapshot(data):
    """Hash regular archive entries in memory. Never extract or run ZIP contents."""
    from io import BytesIO
    try:
        with ZipFile(BytesIO(data)) as z:
            files = [f for f in z.infolist() if not f.is_dir()]
            if not files or len(files)>20000 or sum(f.file_size for f in files)>256*1024*1024:
                raise ValueError("Archive limit")
            roots = {f.filename.split("/")[0] for f in files}
            strip = len(roots)==1 and all("/" in f.filename for f in files)
            result = {}
            for f in files:
                name = f.filename.split("/",1)[1] if strip else f.filename
                if name in result or any(x in ("",".","..") for x in name.split("/")):
                    raise ValueError("Unexpected path")
                result[name]=hashlib.sha256(z.read(f)).hexdigest()
            comment = z.comment.decode("ascii","replace").strip()
            commit = comment if re.fullmatch(r"[A-Fa-f0-9]{40}",comment) else ""
            return dict(files=result,commit=commit)
    except (BadZipFile, RuntimeError, OSError, EOFError) as exc:
        raise ValueError("Invalid archive") from exc


# Only inspect source files. Nothing from an archive becomes a filesystem path.
_CODE = set("py pyw sql ddl dml sh bash ps1 bat cmd js mjs cjs ts jsx tsx vue html css java kt scala go rs c h cpp hpp cs rb php r lua swift groovy pl dart sass scss".split())
_SKIP = set("vendor node_modules dist target build __pycache__ venv out coverage generated".split())
_PRIVATE = re.compile(r"(?i)password|passwd|pwd\b|secret|api[_-]?key|access[_-]?key|token|authorization|bearer\s|://[^/\s]+:[^/\s]+@|gh[pousr]_|github_pat_|sk-[\w-]{12,}|AKIA[A-Z0-9]{16}")


def team_sources(raw, folder):
    from io import BytesIO
    sources, skipped, used = {}, 0, 0
    # Called only after snapshot() validates the archive and expanded size.
    with ZipFile(BytesIO(raw)) as z:
        files = [f for f in z.infolist() if not f.is_dir()]
        strip = len({f.filename.split("/")[0] for f in files}) == 1 and all("/" in f.filename for f in files)
        for f in sorted(files, key=lambda item:item.filename):
            path = f.filename.split("/",1)[1] if strip else f.filename
            if folder and not path.startswith(folder+"/"):
                continue
            parts = path.lower().split("/")
            name = parts[-1]
            if name.rsplit(".",1)[-1] not in _CODE and name not in ("dockerfile","makefile"):
                continue
            if (any(x.startswith(".") or x in _SKIP for x in parts) or
                    name.endswith((".min.js",".min.css")) or _PRIVATE.search(name) or
                    len(path)>500 or f.file_size>512*1024 or used+f.file_size>8*1024*1024 or
                    stat.S_ISLNK(f.external_attr >> 16)):
                skipped += 1
                continue
            content = z.read(f)
            try:
                text = content.decode("utf-8-sig")
            except UnicodeError:
                try:
                    text = content.decode("cp949")
                except UnicodeError:
                    skipped += 1
                    continue
            if "\x00" in text or "PRIVATE KEY-----" in text or not text.strip():
                skipped += 1
                continue
            sources[path] = "\n".join("[보안 정보 제외]" if _PRIVATE.search(line) else line for line in text.splitlines())
            used += f.file_size
    return sources, skipped
