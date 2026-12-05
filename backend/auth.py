"""Local identity store. All writes use the caller's SQLite transaction."""
import hashlib
import hmac
import re
import secrets
import time

ROLES = ("manager", "chef", "cook")
ROUNDS = 600000
SESSION_SECONDS = 28800

def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
        role TEXT NOT NULL CHECK(role IN ('manager','chef','cook')),
        salt BLOB NOT NULL, password_hash BLOB NOT NULL,
        rounds INTEGER NOT NULL CHECK(rounds>=600000),
        active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT""")
    db.execute("""CREATE TABLE IF NOT EXISTS sessions(
        token_hash TEXT PRIMARY KEY NOT NULL,
        user_id INTEGER NOT NULL REFERENCES users(id),
        expires INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT""")
    db.execute("""CREATE TABLE IF NOT EXISTS auth_audit(
        id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
        event TEXT NOT NULL, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT""")
    db.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)")

def derive(password, salt, rounds=ROUNDS):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)

def digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def create(db, username, password, role):
    if not isinstance(username,str) or not re.fullmatch(r"[a-z0-9_.-]{3,64}",username):
        raise ValueError("Invalid username")
    if role not in ROLES or not isinstance(password,str) or not 12<=len(password)<=256:
        raise ValueError("Invalid role or password")
    salt=secrets.token_bytes(32)
    uid=db.execute("INSERT INTO users(username,role,salt,password_hash,rounds) VALUES(?,?,?,?,?)",
        (username,role,salt,derive(password,salt),ROUNDS)).lastrowid
    db.execute("INSERT INTO auth_audit(user_id,event) VALUES(?,?)",(uid,"created"))
    return uid

def login(db, username, password):
    if not isinstance(username,str) or not isinstance(password,str) or len(username)>64 or len(password)>256:
        return None
    row=db.execute("SELECT id,role,salt,password_hash,rounds,active FROM users WHERE username=?",(username,)).fetchone()
    value=derive(password,row[2] if row else bytes(32),row[4] if row else ROUNDS)
    if not row or not hmac.compare_digest(value,row[3]) or not row[5]:
        db.execute("INSERT INTO auth_audit(user_id,event) VALUES(?,?)",(row[0] if row else None,"login_failed"))
        return None
    token=secrets.token_urlsafe(32)
    now=int(time.time())
    db.execute("DELETE FROM sessions WHERE expires<=?",(now,))
    db.execute("INSERT INTO sessions(token_hash,user_id,expires) VALUES(?,?,?)",(digest(token),row[0],now+SESSION_SECONDS))
    db.execute("INSERT INTO auth_audit(user_id,event) VALUES(?,?)",(row[0],"login"))
    return {"token":token,"username":username,"role":row[1],"expires":now+SESSION_SECONDS}

def principal(db, token):
    if not isinstance(token,str) or not 1<=len(token)<=128:
        return None
    row=db.execute("""SELECT u.id,u.username,u.role FROM sessions s JOIN users u ON u.id=s.user_id
        WHERE s.token_hash=? AND s.expires>? AND u.active=1""",(digest(token),int(time.time()))).fetchone()
    return dict(zip(("id","username","role"),row)) if row else None

def logout(db, token):
    p=principal(db,token)
    db.execute("DELETE FROM sessions WHERE token_hash=?",(digest(token),))
    if p: db.execute("INSERT INTO auth_audit(user_id,event) VALUES(?,?)",(p["id"],"logout"))

def permitted(role, action):
    return action in {
        "manager":{"state","admin","kitchen","receipt"},
        "chef":{"kitchen","receipt"},
        "cook":{"kitchen"},
    }.get(role,set())
