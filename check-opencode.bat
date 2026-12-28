@echo off
setlocal
set "python_cmd=py -3"
where py >nul 2>nul
if errorlevel 1 set "python_cmd=python"
%python_cmd% -I -c "import sys; from pathlib import Path; exec(Path(sys.argv[1]).read_text(encoding='utf-8').split('# BEGIN_PYTHON' + chr(10), 1)[1])" "%~f0"
set "result=%errorlevel%"
if not "%result%"=="0" echo Check failed. Python 3.9 or newer is required.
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
        cols = {row[1] for row in db.execute("PRAGMA table_info(session)")}
        if not {"parent_id", "directory"} <= cols:
            print("UNSUPPORTED_SCHEMA")
            return
        sql = "SELECT COUNT(*), COUNT(DISTINCT NULLIF(directory, '')) FROM session WHERE parent_id IS NULL"
        if "time_archived" in cols:
            sql += " AND time_archived IS NULL"
        sessions, folders = db.execute(sql).fetchone()
        print("Sessions =", sessions)
        print("Folders  =", folders)

try:
    check(Path.home() / ".local" / "share" / "opencode" / "opencode.db")
except (sqlite3.Error, OSError):
    print("DB_READ_ERROR")
