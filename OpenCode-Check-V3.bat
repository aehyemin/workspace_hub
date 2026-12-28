@echo off
setlocal DisableDelayedExpansion
title OpenCode Check V3
set "report=%~dp0OpenCode-result-%RANDOM%-%RANDOM%.txt"
> "%report%" echo OpenCode Check V3
if not exist "%report%" (
    echo Cannot save the result here. Copy this file to Downloads and retry.
    pause
    exit /b 1
)
set "python_cmd=py -3"
where py >nul 2>nul
if errorlevel 1 set "python_cmd=python"
%python_cmd% -I -c "import sys; from pathlib import Path; exec(Path(sys.argv[1]).read_text(encoding='utf-8').split('# BEGIN_PYTHON' + chr(10), 1)[1])" "%~f0" >> "%report%" 2>nul
set "result=%errorlevel%"
if not "%result%"=="0" >> "%report%" echo PYTHON_CHECK_FAILED - Python 3.9 or newer required
type "%report%"
start "" "%SystemRoot%\System32\notepad.exe" "%report%"
pause
exit /b %result%
# BEGIN_PYTHON
import sqlite3
from contextlib import closing

def check(path):
    if not path.is_file():
        print("DB_NOT_FOUND")
        return
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name in ("session_v2", "session"):
            if name not in tables:
                continue
            cols = {row[1] for row in db.execute(f"PRAGMA table_info({name})")}
            print("Schema =", name)
            missing = sorted({"id","title","directory","parent_id","time_updated"} - cols)
            if missing:
                print("Missing =", ", ".join(missing))
                continue
            sql = f"SELECT COUNT(*), COUNT(DISTINCT NULLIF(directory, '')) FROM {name} WHERE parent_id IS NULL"
            if "time_archived" in cols:
                sql += " AND time_archived IS NULL"
            sessions, folders = db.execute(sql).fetchone()
            print("Sessions =", sessions)
            print("Folders  =", folders)
        if not tables.intersection({"session", "session_v2"}):
            print("NO_SESSION_TABLE" if tables else "EMPTY_DB")
        print("Storage =", ", ".join(sorted(tables & {"message","part","session_message","session_part"})) or "unknown")

try:
    check(Path.home() / ".local" / "share" / "opencode" / "opencode.db")
except (sqlite3.Error, OSError) as exc:
    print("DB_READ_ERROR", type(exc).__name__)
