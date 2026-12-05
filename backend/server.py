"""LF 0.9.2.1: trusted local pilot, Python 3.10+, no dependencies."""
import argparse, json, os, sqlite3, hmac, secrets
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from contextlib import closing

ROOT = Path(__file__).resolve().parent.parent
KEYS = {"lf-demo-prices-v04", "lf-v05-rules", "lf-v06-kitchen", "lf-v07-stock", "lf-v08-simulations", "lf-v092-catalog"}
MAX_BODY = 5_000_000

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision > 0))")
            db.commit()
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        return db
    def read(self):
        with closing(self.connect()) as db:
            return {k: {"value":v,"revision":r} for k,v,r in db.execute("SELECT key,value,revision FROM state")}
    def write(self,key,value,expected):
        if key not in KEYS or not isinstance(value,str) or type(expected) is not int or expected < 0:
            raise ValueError("Invalid state")
        if len(value.encode()) > MAX_BODY: raise ValueError("Too large")
        if key != "lf-demo-prices-v04":
            obj=json.loads(value)
            if not isinstance(obj,list if key=="lf-v08-simulations" else dict): raise ValueError("Invalid JSON type")
        with closing(self.connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row=db.execute("SELECT revision FROM state WHERE key=?",(key,)).fetchone()
                current=row[0] if row else 0
                if current != expected: return None
                rev=current+1
                db.execute("INSERT INTO state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, revision=excluded.revision",(key,value,rev))
                return rev
    def backup(self,destination):
        with closing(self.connect()) as source, closing(sqlite3.connect(destination)) as target:
            source.backup(target)

def handler(store,token):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT),**kw)
        def end_headers(self):
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            super().end_headers()
        def reply(self,status,data):
            raw=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(raw))); self.end_headers(); self.wfile.write(raw)
        def authorized(self):
            return hmac.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+token).encode())
        def do_GET(self):
            path=urlsplit(self.path).path
            if path=="/api/health": return self.reply(200,{"version":"0.9.2.1","mode":"sqlite"})
            if path=="/api/state":
                if not self.authorized(): return self.reply(401,{"error":"Access denied"})
                return self.reply(200,store.read())
            if path=="/": self.path="/index.html"
            elif path not in ("/index.html","/catalog-editor.js") and not (path.startswith("/cookbook/") and path.endswith(".cook") and ".." not in path and "%" not in path and "\\" not in path):
                return self.reply(404,{"error":"Not found"})
            return super().do_GET()
        def do_HEAD(self): self.reply(405,{"error":"Not supported"})
        def do_POST(self):
            if urlsplit(self.path).path!="/api/state": return self.reply(404,{"error":"Not found"})
            if not self.authorized(): return self.reply(401,{"error":"Access denied"})
            origin=self.headers.get("Origin")
            if origin and origin!="http://"+self.headers.get("Host",""): return self.reply(403,{"error":"Origin denied"})
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=MAX_BODY: return self.reply(413,{"error":"Size limit"})
                data=json.loads(self.rfile.read(n))
                rev=store.write(data["key"],data["value"],data["expected"])
                return self.reply(409 if rev is None else 200,{"error":"Revision conflict; reload" } if rev is None else {"revision":rev})
            except (ValueError,KeyError,TypeError): return self.reply(400,{"error":"Invalid payload"})
            except sqlite3.Error: return self.reply(503,{"error":"Database unavailable"})
    return Handler

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--host",default="127.0.0.1")
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--db",default=str(Path.home()/".langue-fourchue"/"pilot.sqlite"))
    p.add_argument("--backup",help="Write consistent SQLite backup to new file and exit")
    a=p.parse_args(); store=Store(a.db)
    if a.backup:
        dst=Path(a.backup)
        if dst.exists(): p.error("Backup destination must not exist")
        store.backup(dst); print("Backup:",dst); return
    token=os.environ.get("LF_PILOT_TOKEN") or secrets.token_urlsafe(24)
    if len(token)<20: p.error("LF_PILOT_TOKEN must have at least 20 characters")
    print(f"LF 0.9.2.1: http://{a.host}:{a.port}",flush=True)
    print("Pilot access code:",token,flush=True)
    print("Fictitious data only. Trusted network; HTTP is not encrypted.",flush=True)
    ThreadingHTTPServer((a.host,a.port),handler(store,token)).serve_forever()
if __name__=="__main__": main()
