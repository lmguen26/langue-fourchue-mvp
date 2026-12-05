import json
import tempfile
import threading
import unittest
from pathlib import Path
from contextlib import closing
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from server import Store, handler
import auth

class AuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"auth.sqlite")
        with closing(self.store.connect()) as db, db:
            for role in auth.ROLES:
                auth.create(db,role+"-test","fictional-password-"+role,role)
    def test_storage_and_revocation(self):
        with closing(self.store.connect()) as db, db:
            self.assertIsNone(auth.login(db,"chef-test","incorrect"))
            result=auth.login(db,"chef-test","fictional-password-chef")
            token=result["token"]
            self.assertEqual(auth.principal(db,token)["role"],"chef")
            self.assertEqual(db.execute("SELECT token_hash FROM sessions").fetchone()[0],auth.digest(token))
            self.assertNotEqual(db.execute("SELECT password_hash FROM users WHERE username='chef-test'").fetchone()[0],b"fictional-password-chef")
            auth.logout(db,token)
            self.assertIsNone(auth.principal(db,token))
            token=auth.login(db,"chef-test","fictional-password-chef")["token"]
            db.execute("UPDATE sessions SET expires=0")
            self.assertIsNone(auth.principal(db,token))
            token=auth.login(db,"chef-test","fictional-password-chef")["token"]
            db.execute("UPDATE users SET active=0 WHERE username='chef-test'")
            self.assertIsNone(auth.principal(db,token))
            self.assertIsNone(auth.login(db,"chef-test","fictional-password-chef"))
    def test_http_permissions(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),handler(self.store,None))
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        base="http://127.0.0.1:"+str(server.server_port)
        def call(path,token=None,body=None):
            headers={"Content-Type":"application/json"}
            if token: headers["Authorization"]="Bearer "+token
            req=Request(base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
            try:
                with urlopen(req,timeout=5) as res: return res.status,json.load(res)
            except HTTPError as e:
                with e: return e.code,json.load(e)
        self.assertEqual(call("/api/state")[0],401)
        self.assertEqual(call("/api/state","fake")[0],401)
        tokens={}
        for role in auth.ROLES:
            status,result=call("/api/auth/login",body={"username":role+"-test","password":"fictional-password-"+role})
            self.assertEqual(status,200)
            tokens[role]=result["token"]
        self.assertEqual(call("/api/state",tokens["manager"])[0],200)
        for role in ("chef","cook"):
            token=tokens[role]
            self.assertNotEqual(call("/api/state",token)[0],200)
            self.assertEqual(call("/api/admin/users",token)[0],403)
            self.assertEqual(call("/api/state/batch",token,{"changes":[]})[0],403)
            self.assertEqual(call("/api/kitchen",token)[0],200)
        self.assertEqual(call("/api/receipts",tokens["cook"],{})[0],403)
        self.assertEqual(call("/api/admin/users",tokens["manager"])[0],200)
        self.assertEqual(call("/api/auth/logout",tokens["chef"],{})[0],200)
        self.assertEqual(call("/api/kitchen",tokens["chef"])[0],401)
