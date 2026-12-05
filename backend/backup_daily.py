"""Verified rotating backups. Invoke daily via OS scheduler. Never prune after failure."""
import argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path
import re
from admin import copy_verified

def run(source,directory,days=30):
    if type(days) is not int or days<1: raise ValueError("Retention must be positive")
    directory=Path(directory)
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    now=datetime.now(timezone.utc)
    destination=directory/("lf-"+now.strftime("%Y%m%dT%H%M%S%fZ")+".sqlite")
    copy_verified(source,destination)
    cutoff=now-timedelta(days=days)
    for p in directory.iterdir():
        if not p.is_file() or p.is_symlink() or not re.fullmatch(r"lf-\d{8}T\d{12}Z\.sqlite",p.name): continue
        stamp=datetime.strptime(p.name[3:-7],"%Y%m%dT%H%M%S%fZ").replace(tzinfo=timezone.utc)
        if stamp<cutoff and p!=destination: p.unlink()
    return destination

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=Path.home()/".langue-fourchue"/"pilot.sqlite")
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--days",type=int,default=30)
    a=p.parse_args()
    print(run(a.db,a.directory,a.days))
