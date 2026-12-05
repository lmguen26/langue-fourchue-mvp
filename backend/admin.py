"""Local administration: verify, create consistent backups and restore to a NEW file."""
import argparse, sqlite3, os
from pathlib import Path
from contextlib import closing

def open_ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)

def verify(path):
    with closing(open_ro(path)) as db:
        issues=db.execute("PRAGMA integrity_check").fetchall()
        if issues!=[("ok",)]: raise ValueError(str(issues))
        if db.execute("PRAGMA foreign_key_check").fetchone(): raise ValueError("Foreign key violation")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='state'").fetchone(): raise ValueError("Not an LF state database")
        return db.execute("SELECT key,revision FROM state ORDER BY key").fetchall()

def copy_verified(source,dest):
    dest=Path(dest)
    if dest.exists(): raise FileExistsError(dest)
    verify(source)
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with closing(open_ro(source)) as src, closing(sqlite3.connect(dest)) as target:
            src.backup(target)
        verify(dest)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return dest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("verify","backup","restore"):
        cmd=sub.add_parser(name)
        cmd.add_argument("source",type=Path)
        if name!="verify": cmd.add_argument("destination",type=Path)
    a=p.parse_args()
    if a.command=="verify":
        for key,rev in verify(a.source): print(key,rev)
    else:
        print(copy_verified(a.source,a.destination))
if __name__=="__main__": main()
