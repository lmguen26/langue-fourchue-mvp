"""LF 0.9.9.3: trusted local pilot, Python 3.10+, no dependencies."""
import argparse, json, os, sqlite3, hmac, secrets, ssl, re
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from contextlib import closing
from state_validation import validate
from recipe_versions import initialize, archive_plan
from operations import receipt
import auth
import transactions
import cooklang_native
import threading, time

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
            db.execute("CREATE TABLE IF NOT EXISTS state_audit (id INTEGER PRIMARY KEY, key TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0), at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(key,revision)) STRICT")
            initialize(db)
            auth.initialize(db)
            transactions.initialize(db)
            db.commit()
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("PRAGMA foreign_keys=ON")
        return db
    def read(self):
        with closing(self.connect()) as db:
            return {k: {"value":v,"revision":r} for k,v,r in db.execute("SELECT key,value,revision FROM state")}
    def write(self,key,value,expected):
        result=self.write_many([{"key":key,"value":value,"expected":expected}])
        return None if result is None else result[key]
    def write_many(self, changes):
        if not isinstance(changes,list) or not 1<=len(changes)<=len(KEYS): raise ValueError("Invalid batch")
        seen=set()
        for c in changes:
            if not isinstance(c,dict): raise ValueError("Invalid change")
            key,value,expected=c["key"],c["value"],c["expected"]
            if key not in KEYS or key in seen or not isinstance(value,str) or type(expected) is not int or expected<0: raise ValueError("Invalid state")
            if len(value.encode())>MAX_BODY: raise ValueError("Too large")
            validate(key,value)
            seen.add(key)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for c in changes:
                row=db.execute("SELECT revision FROM state WHERE key=?",(c["key"],)).fetchone()
                if (row[0] if row else 0)!=c["expected"]: return None
            revisions={}
            for c in changes:
                key=c["key"]; rev=c["expected"]+1
                if key=="lf-v06-kitchen": archive_plan(db,json.loads(c["value"]).get("plan"))
                db.execute("INSERT INTO state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,revision=excluded.revision",(key,c["value"],rev))
                db.execute("INSERT INTO state_audit(key,revision) VALUES(?,?)",(key,rev))
                revisions[key]=rev
            return revisions
    def receive(self, data):
        key="lf-v07-stock"
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT value,revision FROM state WHERE key=?",(key,)).fetchone()
            if not row: raise ValueError("Initialize stock first")
            stock=json.loads(row[0])
            changed=receipt(stock,data["order_id"],data["amount"],data["close"],data["request_id"])
            if not changed: return {"value":row[0],"revision":row[1]}
            if type(data["expected"]) is not int or data["expected"]!=row[1]: return None
            value=json.dumps(stock,ensure_ascii=False,allow_nan=False)
            validate(key,value)
            rev=row[1]+1
            db.execute("UPDATE state SET value=?,revision=? WHERE key=?",(value,rev,key))
            db.execute("INSERT INTO state_audit(key,revision) VALUES(?,?)",(key,rev))
            return {"value":value,"revision":rev}
    def command(self,action,data,principal):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return transactions.execute(db,action,data,principal)
    def backup(self,destination):
        with closing(self.connect()) as source, closing(sqlite3.connect(destination)) as target:
            source.backup(target)

def handler(store,token,secure=False):
    command_paths={"/api/stock/adjustments":"adjust","/api/batches/start":"start","/api/batches/close":"close","/api/batches/consume":"consume","/api/plans/publish":"publish","/api/orders":"order","/api/receipts":"receipt"}
    attempts={}
    lock=threading.Lock()
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT),**kw)
        def end_headers(self):
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","frame-ancestors 'none'; base-uri 'self'; object-src 'none'")
            super().end_headers()
        def reply(self,status,data):
            raw=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(raw))); self.end_headers(); self.wfile.write(raw)
        def bearer(self):
            value=self.headers.get("Authorization","")
            return value[7:] if value.startswith("Bearer ") else ""
        def principal(self):
            key=self.bearer()
            if not key: return None
            if token and hmac.compare_digest(key.encode(),token.encode()):
                return {"id":None,"username":"local-pilot","role":"manager"}
            with closing(store.connect()) as db: return auth.principal(db,key)
        def authorized(self):
            p=self.principal()
            return bool(p and auth.permitted(p["role"],"state"))
        def do_GET(self):
            path=urlsplit(self.path).path
            if path=="/api/health": return self.reply(200,{"version":"0.9.9.3","mode":"sqlite"})
            if path=="/api/auth/me":
                p=self.principal()
                return self.reply(200,p) if p else self.reply(401,{"error":"Access denied"})
            if path=="/api/admin/users":
                if not self.authorized(): return self.reply(403,{"error":"Manager required"})
                with closing(store.connect()) as db:
                    rows=[dict(zip(("id","username","role","active"),r)) for r in db.execute("SELECT id,username,role,active FROM users ORDER BY username")]
                return self.reply(200,rows)
            if path=="/api/stock":
                p=self.principal()
                if not p: return self.reply(401,{"error":"Access denied"})
                if p["role"] not in ("manager","chef"): return self.reply(403,{"error":"Permission denied"})
                row=store.read().get("lf-v07-stock")
                return self.reply(200,row or {"value":"{\"moves\":[],\"orders\":[],\"plans\":{}}","revision":0})
            if path=="/api/kitchen":
                p=self.principal()
                if not p: return self.reply(401,{"error":"Access denied"})
                row=store.read().get("lf-v06-kitchen")
                return self.reply(200,row or {"value":"{}","revision":0})
            if path=="/api/audit":
                if not self.authorized(): return self.reply(403,{"error":"Manager required"})
                with closing(store.connect()) as db:
                    rows=[dict(zip(("request_id","action","actor","created_at"),r)) for r in db.execute("SELECT request_id,action,actor,created_at FROM business_commands ORDER BY rowid DESC LIMIT 200")]
                return self.reply(200,rows)
            if path=="/api/admin/status":
                if not self.authorized(): return self.reply(401,{"error":"Access denied"})
                with closing(store.connect()) as db:
                    integrity=db.execute("PRAGMA quick_check").fetchall()
                    foreign=db.execute("PRAGMA foreign_key_check").fetchall()
                    revisions=dict(db.execute("SELECT key,revision FROM state"))
                    archived=db.execute("SELECT count(*) FROM recipe_versions").fetchone()[0]
                return self.reply(200,{"integrity":integrity==[("ok",)] and not foreign,"revisions":revisions,"recipe_versions":archived,"sqlite_version":sqlite3.sqlite_version})
            if path=="/api/state":
                if not self.authorized(): return self.reply(401,{"error":"Access denied"})
                return self.reply(200,store.read())
            if path=="/": path="/operations.html" if token is None else "/index.html"
            if path not in ("/index.html","/catalog-editor.js","/operations.html","/operations-ui.js") and not re.fullmatch(r"/cookbook/(fr|es)/REC-[A-Za-z0-9-]+\.cook",path):
                return self.reply(404,{"error":"Not found"})
            target=(ROOT/path.lstrip("/")).resolve()
            if not target.is_relative_to(ROOT) or not target.is_file(): return self.reply(404,{"error":"Not found"})
            self.path=path
            return super().do_GET()
        def do_HEAD(self): self.reply(405,{"error":"Not supported"})
        def do_POST(self):
            path=urlsplit(self.path).path
            if path not in ("/api/state","/api/state/batch","/api/receipts","/api/auth/login","/api/auth/logout","/api/admin/users","/api/recipes/validate") and path not in command_paths: return self.reply(404,{"error":"Not found"})
            p=self.principal()
            if path!="/api/auth/login" and not p: return self.reply(401,{"error":"Access denied"})
            if path=="/api/recipes/validate":
                if p["role"] not in ("manager","chef"): return self.reply(403,{"error":"Permission denied"})
            elif path in command_paths:
                action=command_paths[path]
                allowed=p["role"] in (("manager","chef","cook") if action in ("start","close") else ("manager","chef"))
                if not allowed: return self.reply(403,{"error":"Permission denied"})
            elif path not in ("/api/auth/login","/api/auth/logout") and not auth.permitted(p["role"],"receipt" if path=="/api/receipts" else "state"):
                return self.reply(403,{"error":"Permission denied"})
            origin=self.headers.get("Origin")
            if origin and origin!=("https://" if secure else "http://")+self.headers.get("Host",""): return self.reply(403,{"error":"Origin denied"})
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=MAX_BODY: return self.reply(413,{"error":"Size limit"})
                data=json.loads(self.rfile.read(n))
                if path=="/api/recipes/validate":
                    with closing(store.connect()) as db:
                        catalog,_=transactions.read_state(db,transactions.CATALOG,{"ingredients":{}})
                    try:
                        parsed,totals,deps=cooklang_native.expand(data["sources"],cooklang_native.catalog(catalog.get("ingredients",{})),data.get("subrecipes",{}))
                    except ValueError as exc: return self.reply(400,{"error":str(exc)})
                    return self.reply(200,{"parsed":parsed,"totals":totals,"dependencies":sorted(deps),"operational_supported":all(x["dimension"]=="mass" for x in totals)})
                if path in command_paths:
                    if path=="/api/receipts" and p["id"] is None:
                        result=store.receive(data)
                        return self.reply(409 if result is None else 200,{"error":"Revision conflict; reload"} if result is None else result)
                    return self.reply(200,store.command(command_paths[path],data,p))
                if path=="/api/auth/login":
                    now=time.monotonic()
                    with lock:
                        for ip in list(attempts):
                            if not any(now-v<60 for v in attempts[ip]): del attempts[ip]
                        ip=self.client_address[0]
                        recent=[v for v in attempts.get(ip,[]) if now-v<60]
                        if len(recent)>=5 or len(attempts)>=10000: return self.reply(429,{"error":"Retry later"})
                        attempts[ip]=recent+[now]
                    with closing(store.connect()) as db, db:
                        result=auth.login(db,data["username"],data["password"])
                    return self.reply(200,result) if result else self.reply(401,{"error":"Invalid credentials"})
                if path=="/api/auth/logout":
                    with closing(store.connect()) as db, db: auth.logout(db,self.bearer())
                    return self.reply(200,{"ok":True})
                if path=="/api/admin/users":
                    with closing(store.connect()) as db, db:
                        uid=auth.create(db,data["username"],data["password"],data["role"])
                    return self.reply(201,{"id":uid})
                if path=="/api/receipts":
                    result=store.receive(data)
                    return self.reply(409 if result is None else 200,{"error":"Revision conflict; reload"} if result is None else result)
                if path=="/api/state/batch":
                    if token is None and any(c["key"] in (transactions.STOCK,transactions.KITCHEN) for c in data["changes"]): return self.reply(403,{"error":"Use business commands for stock and kitchen"})
                    result=store.write_many(data["changes"])
                    return self.reply(409 if result is None else 200,{"error":"Revision conflict; reload"} if result is None else {"revisions":result})
                if token is None and data["key"] in (transactions.STOCK,transactions.KITCHEN): return self.reply(403,{"error":"Use business commands for stock and kitchen"})
                rev=store.write(data["key"],data["value"],data["expected"])
                return self.reply(409 if rev is None else 200,{"error":"Revision conflict; reload" } if rev is None else {"revision":rev})
            except transactions.Conflict as exc: return self.reply(409,{"error":str(exc)})
            except RuntimeError as exc: return self.reply(503,{"error":"Required runtime unavailable"})
            except (ValueError,KeyError,TypeError,AttributeError,IndexError): return self.reply(400,{"error":"Invalid payload"})
            except sqlite3.IntegrityError: return self.reply(409,{"error":"Constraint conflict"})
            except sqlite3.Error: return self.reply(503,{"error":"Database unavailable"})
    return Handler

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--host",default="127.0.0.1")
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--db",default=str(Path.home()/".langue-fourchue"/"pilot.sqlite"))
    p.add_argument("--tls-cert",type=Path)
    p.add_argument("--tls-key",type=Path)
    p.add_argument("--backup",help="Write consistent SQLite backup to new file and exit")
    p.add_argument("--accounts-only",action="store_true",help="Disable shared pilot access")
    p.add_argument("--create-manager",metavar="USERNAME")
    a=p.parse_args()
    if bool(a.tls_cert)!=bool(a.tls_key): p.error("Supply both TLS certificate and key")
    if not a.backup and a.host not in ("127.0.0.1","localhost") and not a.tls_cert: p.error("Non-loopback binding requires TLS")
    store=Store(a.db)
    if a.backup:
        dst=Path(a.backup)
        if dst.exists(): p.error("Backup destination must not exist")
        store.backup(dst); print("Backup:",dst); return
    if a.create_manager:
        import getpass
        password=getpass.getpass("Password: ")
        if password!=getpass.getpass("Confirm password: "): p.error("Passwords differ")
        with closing(store.connect()) as db, db: auth.create(db,a.create_manager,password,"manager")
        print("Manager created"); return
    token=os.environ.get("LF_PILOT_TOKEN")
    if a.accounts_only:
        with closing(store.connect()) as db:
            if not db.execute("SELECT 1 FROM users WHERE role='manager' AND active=1").fetchone(): p.error("Create a manager first")
        token=None
    elif not token:
        if a.host not in ("127.0.0.1","localhost"): p.error("Set persistent LF_PILOT_TOKEN for network access")
        token=secrets.token_urlsafe(24)
        print("Temporary local pilot access code:",token,flush=True)
    if token and len(token)<32: p.error("LF_PILOT_TOKEN must have at least 32 characters")
    secure=bool(a.tls_cert)
    httpd=ThreadingHTTPServer((a.host,a.port),handler(store,token,secure))
    if secure:
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(a.tls_cert,a.tls_key)
        httpd.socket=ctx.wrap_socket(httpd.socket,server_side=True)
    print(f"LF 0.9.9.3: {'https' if secure else 'http'}://{a.host}:{a.port}",flush=True)
    print("Pilot only; use --accounts-only to disable shared access.",flush=True)
    try: httpd.serve_forever()
    finally: httpd.server_close()
if __name__=="__main__": main()
