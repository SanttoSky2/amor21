#!/usr/bin/env python3
"""Amor 21 BETA — plataforma fechada e segura (somente biblioteca padrão).

Banco SQLite + API REST + site/app. Cadastro somente por convite,
18+, autorização do responsável e aprovação da moderação antes de
o perfil ficar visível. Conversa somente após match (aceite mútuo).
Uso:  AMOR21_ADMIN_TOKEN=segredo python3 server.py [--seed-demo]
"""
import argparse, hashlib, hmac, json, math, os, re, secrets, sqlite3, sys, time
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
DB_PATH = Path(os.environ.get("AMOR21_DB", "/tmp/amor21.db" if os.environ.get("RENDER") else BASE / "amor21.db"))
ADMIN_TOKEN = os.environ.get("AMOR21_ADMIN_TOKEN", "")
PORT = int(os.environ.get("PORT", "8787"))
SESSION_DAYS = 30
MAX_BODY = 3_000_000  # fotos em data URL, com limite
RISKY = re.compile(r"(pix|senha|c[oó]digo de verifica|foto [ií]ntima|manda dinheiro|empresta|segredo nosso|n[aã]o conta pra ningu)", re.I)
APK_URL = "https://github.com/SanttoSky2/amor21/raw/main/amor-21-web.apk"
INTERESTS = ["Música","Dança","Futebol","Filmes","Igreja","Praia","Cozinhar","Desenhar","Jogos","Passear","Animais","Capoeira"]

def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def db():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA journal_mode=WAL")
    return c

SCHEMA = """
CREATE TABLE IF NOT EXISTS invites(code TEXT PRIMARY KEY, note TEXT, used_by INTEGER, created_at TEXT, expires_at TEXT);
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, pass_hash TEXT NOT NULL,
 name TEXT NOT NULL, birthdate TEXT NOT NULL, city TEXT DEFAULT '', uf TEXT DEFAULT 'PB',
 gender TEXT DEFAULT '', seeking TEXT DEFAULT 'amizade e amor', bio TEXT DEFAULT '',
 interests TEXT DEFAULT '[]', photos TEXT DEFAULT '[]', lat REAL, lon REAL,
 guardian_name TEXT DEFAULT '', guardian_contact TEXT DEFAULT '', guardian_code_hash TEXT DEFAULT '',
 guardian_ok INTEGER DEFAULT 0, status TEXT DEFAULT 'pending_guardian', -- pending_guardian|pending_moderation|approved|paused|banned
 verified INTEGER DEFAULT 0, is_demo INTEGER DEFAULT 0,
 pref_min_age INTEGER DEFAULT 18, pref_max_age INTEGER DEFAULT 99, pref_max_km INTEGER DEFAULT 100,
 pref_seeking TEXT DEFAULT '', show_me INTEGER DEFAULT 1, notifications INTEGER DEFAULT 1,
 a11y TEXT DEFAULT '{}', consent_at TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER, expires REAL);
CREATE TABLE IF NOT EXISTS swipes(id INTEGER PRIMARY KEY, from_id INTEGER, to_id INTEGER, kind TEXT, created_at TEXT, UNIQUE(from_id,to_id));
CREATE TABLE IF NOT EXISTS matches(id INTEGER PRIMARY KEY, a_id INTEGER, b_id INTEGER, created_at TEXT, UNIQUE(a_id,b_id));
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, match_id INTEGER, from_id INTEGER, body TEXT, kind TEXT DEFAULT 'text', held INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS blocks(blocker_id INTEGER, blocked_id INTEGER, created_at TEXT, PRIMARY KEY(blocker_id,blocked_id));
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, reporter_id INTEGER, reported_id INTEGER, reason TEXT, detail TEXT, status TEXT DEFAULT 'open', created_at TEXT);
CREATE TABLE IF NOT EXISTS meetups(id INTEGER PRIMARY KEY, match_id INTEGER, proposed_by INTEGER, place TEXT, day TEXT, hour TEXT, status TEXT DEFAULT 'proposed', created_at TEXT);
CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, kind TEXT, destination TEXT, body TEXT, sent INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, actor TEXT, action TEXT, detail TEXT, created_at TEXT);
"""

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with db() as c: c.executescript(SCHEMA)

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"{salt}${h}"
def check_pw(pw, stored):
    try: return hmac.compare_digest(hash_pw(pw, stored.split("$")[0]), stored)
    except Exception: return False
def age_of(birth):
    b = date.fromisoformat(birth); t = date.today()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))
def dist_km(a, b):
    if None in (a["lat"], a["lon"], b["lat"], b["lon"]): return None
    R=6371; p1,p2=math.radians(a["lat"]),math.radians(b["lat"])
    dphi=math.radians(b["lat"]-a["lat"]); dl=math.radians(b["lon"]-a["lon"])
    x=math.sin(dphi/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return round(2*R*math.asin(math.sqrt(x)))
def public_user(u, me=None):
    d = {k: u[k] for k in ("id","name","city","uf","gender","seeking","bio","verified","is_demo","status","guardian_ok")}
    d["age"] = age_of(u["birthdate"]); d["interests"] = json.loads(u["interests"] or "[]")
    d["photos"] = json.loads(u["photos"] or "[]")
    if me is not None:
        d["distance_km"] = dist_km(me, u)
        d["common"] = [i for i in d["interests"] if i in json.loads(me["interests"] or "[]")]
    return d
def own_user(u):
    d = public_user(u); d["email"]=u["email"]
    for k in ("pref_min_age","pref_max_age","pref_max_km","pref_seeking","show_me","notifications","guardian_name","guardian_contact"):
        d[k]=u[k]
    d["a11y"]=json.loads(u["a11y"] or "{}"); return d
def audit(c, actor, action, detail=""):
    c.execute("INSERT INTO audit(actor,action,detail,created_at) VALUES(?,?,?,?)",(actor,action,detail,now()))

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj, code=200):
        body=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(body))); self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Access-Control-Allow-Headers","Content-Type, Authorization, X-Admin-Token")
        self.send_header("Access-Control-Allow-Methods","GET, POST, OPTIONS")
        self.end_headers(); self.wfile.write(body)
    def body(self):
        n=int(self.headers.get("Content-Length") or 0)
        if n>MAX_BODY: raise ValueError("Arquivo grande demais")
        raw=self.rfile.read(n) if n else b"{}"
        return json.loads(raw or b"{}")
    def me(self, c):
        tok=(self.headers.get("Authorization") or "").replace("Bearer ","").strip()
        if not tok: return None
        th=hashlib.sha256(tok.encode()).hexdigest()
        row=c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>?",(th,time.time())).fetchone()
        return row
    def admin_ok(self):
        tok=self.headers.get("X-Admin-Token") or ""
        return bool(ADMIN_TOKEN) and hmac.compare_digest(tok, ADMIN_TOKEN)
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Access-Control-Allow-Headers","Content-Type, Authorization, X-Admin-Token")
        self.send_header("Access-Control-Allow-Methods","GET, POST, OPTIONS")
        self.send_header("Content-Length","0"); self.end_headers()
    def do_GET(self):
        p=urlparse(self.path); path=p.path
        try:
            if path in ("/download","/baixar","/amor-21.apk","/download/amor-21.apk"):
                self.send_response(302); self.send_header("Location",APK_URL)
                self.send_header("Cache-Control","no-store"); self.end_headers(); return
            if path.startswith("/api/"): return self.api_get(path, parse_qs(p.query))
            files={"/":"index.html","/app":"app.html","/admin":"admin.html","/privacidade":"privacidade.html","/privacidade.html":"privacidade.html","/termos":"termos.html","/termos.html":"termos.html"}
            if path in files: return self.serve(STATIC/files[path])
            if path in ("/arte-amor21.webp","/app/arte-amor21.webp"): return self.serve(STATIC/"arte-amor21.webp")
            if path.startswith("/static/"):
                f=(STATIC/path[8:]).resolve()
                if STATIC.resolve() in f.parents and f.is_file(): return self.serve(f)
            self.send_json({"error":"Não achei"},404)
        except Exception as e: self.send_json({"error":str(e)},500)
    def serve(self, f):
        if not f.is_file(): return self.send_json({"error":"Não achei"},404)
        types={".html":"text/html; charset=utf-8",".webp":"image/webp",".png":"image/png",".jpg":"image/jpeg",".css":"text/css",".js":"text/javascript"}
        data=f.read_bytes(); self.send_response(200)
        self.send_header("Content-Type",types.get(f.suffix,"application/octet-stream"))
        self.send_header("Content-Length",str(len(data))); self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers(); self.wfile.write(data)
    def api_get(self, path, q):
        with db() as c:
            if path=="/api/health":
                return self.send_json({"ok":True,"app":"Amor 21","version":"web-3.1","features":["match","chat","camera-efeitos","localizacao-distancia","acessibilidade","responsavel","moderacao","download-apk"],"users":c.execute("SELECT COUNT(*) FROM users").fetchone()[0]})
            if path.startswith("/api/admin/"):
                if not self.admin_ok(): return self.send_json({"error":"Token de moderação inválido ou não configurado"},403)
                if path=="/api/admin/queue":
                    users=[own_user(u) for u in c.execute("SELECT * FROM users WHERE status IN ('pending_guardian','pending_moderation') ORDER BY id")]
                    reports=[dict(r) for r in c.execute("SELECT * FROM reports WHERE status='open' ORDER BY id DESC")]
                    held=[dict(r) for r in c.execute("SELECT * FROM messages WHERE held=1 ORDER BY id DESC")]
                    outbox=[dict(r) for r in c.execute("SELECT * FROM outbox WHERE sent=0 ORDER BY id")]
                    invites=[dict(r) for r in c.execute("SELECT * FROM invites ORDER BY created_at DESC LIMIT 50")]
                    return self.send_json({"users":users,"reports":reports,"held":held,"outbox":outbox,"invites":invites})
                return self.send_json({"error":"Não achei"},404)
            me=self.me(c)
            if not me: return self.send_json({"error":"Entre primeiro"},401)
            if path=="/api/me": return self.send_json({"user":own_user(me)})
            if path=="/api/discover":
                if me["status"]!="approved": return self.send_json({"cards":[],"waiting":me["status"]})
                rows=c.execute("""SELECT * FROM users u WHERE u.id!=? AND u.status='approved' AND u.show_me=1
                  AND u.id NOT IN (SELECT to_id FROM swipes WHERE from_id=?)
                  AND u.id NOT IN (SELECT blocked_id FROM blocks WHERE blocker_id=?)
                  AND u.id NOT IN (SELECT blocker_id FROM blocks WHERE blocked_id=?) ORDER BY u.verified DESC,u.id""",
                  (me["id"],me["id"],me["id"],me["id"])).fetchall()
                cards=[]
                for u in rows:
                    a=age_of(u["birthdate"]); d=dist_km(me,u)
                    if not (me["pref_min_age"]<=a<=me["pref_max_age"]): continue
                    if d is not None and d>me["pref_max_km"]: continue
                    if me["pref_seeking"] and u["gender"] and u["gender"]!=me["pref_seeking"]: continue
                    cards.append(public_user(u,me))
                # gostos em comum primeiro
                cards.sort(key=lambda x:-len(x.get("common",[])))
                return self.send_json({"cards":cards[:20]})
            if path=="/api/matches":
                rows=c.execute("SELECT * FROM matches WHERE a_id=? OR b_id=? ORDER BY id DESC",(me["id"],me["id"])).fetchall()
                out=[]
                for m in rows:
                    other_id=m["b_id"] if m["a_id"]==me["id"] else m["a_id"]
                    if c.execute("SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR (blocker_id=? AND blocked_id=?)",(me["id"],other_id,other_id,me["id"])).fetchone(): continue
                    u=c.execute("SELECT * FROM users WHERE id=?",(other_id,)).fetchone()
                    last=c.execute("SELECT body,created_at FROM messages WHERE match_id=? AND held=0 ORDER BY id DESC LIMIT 1",(m["id"],)).fetchone()
                    out.append({"match_id":m["id"],"user":public_user(u,me),"last":dict(last) if last else None,"created_at":m["created_at"]})
                return self.send_json({"matches":out})
            if path.startswith("/api/matches/") and path.endswith("/messages"):
                mid=int(path.split("/")[3]); m=self.match_of(c,me,mid)
                if not m: return self.send_json({"error":"Conversa só depois do match"},403)
                msgs=[dict(r) for r in c.execute("SELECT id,from_id,body,kind,held,created_at FROM messages WHERE match_id=? AND (held=0 OR from_id=?) ORDER BY id",(mid,me["id"]))]
                meet=[dict(r) for r in c.execute("SELECT * FROM meetups WHERE match_id=? ORDER BY id DESC LIMIT 1",(mid,))]
                return self.send_json({"messages":msgs,"meetup":meet[0] if meet else None})
            return self.send_json({"error":"Não achei"},404)
    def match_of(self,c,me,mid):
        return c.execute("SELECT * FROM matches WHERE id=? AND (a_id=? OR b_id=?)",(mid,me["id"],me["id"])).fetchone()
    def do_POST(self):
        path=urlparse(self.path).path
        try: data=self.body()
        except Exception as e: return self.send_json({"error":str(e)},400)
        try:
            with db() as c:
                if path=="/api/register": return self.register(c,data)
                if path=="/api/login": return self.login(c,data)
                if path.startswith("/api/admin/"):
                    if not self.admin_ok(): return self.send_json({"error":"Token de moderação inválido ou não configurado"},403)
                    return self.admin_post(c,path,data)
                me=self.me(c)
                if not me: return self.send_json({"error":"Entre primeiro"},401)
                if path=="/api/logout":
                    tok=(self.headers.get("Authorization") or "").replace("Bearer ","")
                    c.execute("DELETE FROM sessions WHERE token_hash=?",(hashlib.sha256(tok.encode()).hexdigest(),)); c.commit()
                    return self.send_json({"ok":True})
                if path=="/api/guardian/confirm": return self.guardian_confirm(c,me,data)
                if path=="/api/profile": return self.profile(c,me,data)
                if path=="/api/settings": return self.settings(c,me,data)
                if path=="/api/swipe": return self.swipe(c,me,data)
                if path=="/api/swipe/undo": return self.undo(c,me)
                if path=="/api/block":
                    oid=int(data["user_id"]); c.execute("INSERT OR IGNORE INTO blocks VALUES(?,?,?)",(me["id"],oid,now())); c.commit()
                    return self.send_json({"ok":True,"message":"Pessoa bloqueada. Ela não fala mais com você."})
                if path=="/api/report":
                    oid=int(data["user_id"])
                    c.execute("INSERT INTO reports(reporter_id,reported_id,reason,detail,created_at) VALUES(?,?,?,?,?)",
                              (me["id"],oid,str(data.get("reason",""))[:80],str(data.get("detail",""))[:500],now())); c.commit()
                    return self.send_json({"ok":True,"message":"Denúncia enviada para a moderação. Obrigado por avisar."})
                if path.startswith("/api/matches/") and path.endswith("/messages"):
                    return self.send_message(c,me,int(path.split("/")[3]),data)
                if path.startswith("/api/matches/") and path.endswith("/meetup"):
                    return self.meetup(c,me,int(path.split("/")[3]),data)
                if path=="/api/delete-me":
                    if not check_pw(str(data.get("password","")), me["pass_hash"]): return self.send_json({"error":"Senha não confere"},403)
                    uid=me["id"]
                    for sql in ["DELETE FROM sessions WHERE user_id=?","DELETE FROM messages WHERE from_id=?",
                                "DELETE FROM matches WHERE a_id=? OR b_id=?","DELETE FROM swipes WHERE from_id=? OR to_id=?",
                                "DELETE FROM blocks WHERE blocker_id=? OR blocked_id=?","DELETE FROM users WHERE id=?"]:
                        c.execute(sql,(uid,uid) if sql.count("?")==2 else (uid,))
                    audit(c,f"user:{uid}","delete-me"); c.commit()
                    return self.send_json({"ok":True,"message":"Conta apagada."})
                return self.send_json({"error":"Não achei"},404)
        except Exception as e: self.send_json({"error":str(e)},500)
    def register(self,c,d):
        email=str(d.get("email","")).strip().lower(); pw=str(d.get("password",""))
        name=str(d.get("name","")).strip()[:40]; birth=str(d.get("birthdate",""))
        invite=str(d.get("invite","")).strip().upper()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$",email): return self.send_json({"error":"E-mail não parece certo"},400)
        if len(pw)<8: return self.send_json({"error":"Senha com pelo menos 8 letras/números"},400)
        if not name: return self.send_json({"error":"Diga seu nome"},400)
        try: age=age_of(birth)
        except Exception: return self.send_json({"error":"Data de nascimento não parece certa"},400)
        if age<18: return self.send_json({"error":"O Amor 21 é só para maiores de 18 anos"},403)
        if not d.get("consent"): return self.send_json({"error":"Precisa aceitar as regras e a privacidade"},400)
        inv=c.execute("SELECT * FROM invites WHERE code=? AND used_by IS NULL",(invite,)).fetchone()
        if not inv: return self.send_json({"error":"Convite não válido. O começo é fechado, por convite."},403)
        gname=str(d.get("guardian_name","")).strip()[:60]; gcontact=str(d.get("guardian_contact","")).strip()[:80]
        if not gname or not gcontact: return self.send_json({"error":"Informe pai, mãe ou responsável (nome e WhatsApp/e-mail)"},400)
        code=f"{secrets.randbelow(900000)+100000}"
        try:
            cur=c.execute("""INSERT INTO users(email,pass_hash,name,birthdate,city,uf,gender,seeking,bio,interests,
              guardian_name,guardian_contact,guardian_code_hash,consent_at,created_at)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (email,hash_pw(pw),name,birth,str(d.get("city",""))[:40],str(d.get("uf","PB"))[:2].upper(),
               str(d.get("gender",""))[:20],str(d.get("seeking","amizade e amor"))[:40],str(d.get("bio",""))[:240],
               json.dumps([i for i in d.get("interests",[]) if i in INTERESTS],ensure_ascii=False),
               gname,gcontact,hashlib.sha256(code.encode()).hexdigest(),now(),now()))
        except sqlite3.IntegrityError: return self.send_json({"error":"Esse e-mail já tem conta. Tente entrar."},409)
        uid=cur.lastrowid
        c.execute("UPDATE invites SET used_by=? WHERE code=?",(uid,invite))
        # Caixa de saída: a equipe envia pelo WhatsApp/e-mail (custo zero, sem envio automático)
        c.execute("INSERT INTO outbox(kind,destination,body,created_at) VALUES(?,?,?,?)",
          ("guardian_code",gcontact,
           f"Olá, {gname}. {name} quer entrar no Amor 21 (amizade e amor para adultos com síndrome de Down). "
           f"Você será contato de segurança: não lê conversas e não escolhe namorado(a). "
           f"Se você autoriza, passe este código para {name}: {code}",now()))
        audit(c,f"user:{uid}","register","pending_guardian"); c.commit()
        return self.send_json({"ok":True,"status":"pending_guardian",
          "message":"Conta criada! Agora pai, mãe ou responsável precisa autorizar com o código que a equipe vai enviar. Depois a moderação confere e libera."})
    def login(self,c,d):
        u=c.execute("SELECT * FROM users WHERE email=?",(str(d.get("email","")).strip().lower(),)).fetchone()
        if not u or not check_pw(str(d.get("password","")),u["pass_hash"]):
            return self.send_json({"error":"E-mail ou senha não conferem"},401)
        if u["status"]=="banned": return self.send_json({"error":"Conta encerrada pela moderação"},403)
        tok=secrets.token_urlsafe(32)
        c.execute("INSERT INTO sessions VALUES(?,?,?)",(hashlib.sha256(tok.encode()).hexdigest(),u["id"],time.time()+SESSION_DAYS*86400))
        c.commit(); return self.send_json({"token":tok,"user":own_user(u)})
    def guardian_confirm(self,c,me,d):
        code=str(d.get("code","")).strip()
        if me["guardian_ok"]: return self.send_json({"ok":True,"status":me["status"]})
        if not hmac.compare_digest(hashlib.sha256(code.encode()).hexdigest(), me["guardian_code_hash"] or ""):
            return self.send_json({"error":"Código não confere. Confira com seu responsável."},403)
        c.execute("UPDATE users SET guardian_ok=1,status='pending_moderation' WHERE id=?",(me["id"],))
        audit(c,f"user:{me['id']}","guardian_ok"); c.commit()
        return self.send_json({"ok":True,"status":"pending_moderation","message":"Responsável autorizou! Agora a moderação confere seu perfil."})
    def profile(self,c,me,d):
        photos=d.get("photos", json.loads(me["photos"] or "[]"))
        if not isinstance(photos,list) or len(photos)>6: return self.send_json({"error":"Até 6 fotos"},400)
        for ph in photos:
            if not (isinstance(ph,str) and ph.startswith("data:image/") and len(ph)<900_000):
                return self.send_json({"error":"Foto inválida ou grande demais"},400)
        lat,lon=d.get("lat",me["lat"]),d.get("lon",me["lon"])
        try:
            lat=round(float(lat),2) if lat is not None else None
            lon=round(float(lon),2) if lon is not None else None
            if lat is not None and not (-90<=lat<=90): raise ValueError
            if lon is not None and not (-180<=lon<=180): raise ValueError
        except Exception: return self.send_json({"error":"Localização inválida"},400)
        c.execute("""UPDATE users SET name=?,city=?,uf=?,gender=?,seeking=?,bio=?,interests=?,photos=?,lat=?,lon=? WHERE id=?""",
          (str(d.get("name",me["name"]))[:40],str(d.get("city",me["city"]))[:40],str(d.get("uf",me["uf"]))[:2].upper(),
           str(d.get("gender",me["gender"]))[:20],str(d.get("seeking",me["seeking"]))[:40],str(d.get("bio",me["bio"]))[:240],
           json.dumps([i for i in d.get("interests",[]) if i in INTERESTS],ensure_ascii=False),
           json.dumps(photos), lat, lon, me["id"]))
        # perfil alterado volta pra conferência se ainda não aprovado; aprovado segue, moderação vê denúncias
        c.commit(); u=c.execute("SELECT * FROM users WHERE id=?",(me["id"],)).fetchone()
        return self.send_json({"ok":True,"user":own_user(u)})
    def settings(self,c,me,d):
        c.execute("""UPDATE users SET pref_min_age=?,pref_max_age=?,pref_max_km=?,pref_seeking=?,show_me=?,notifications=?,a11y=? WHERE id=?""",
          (max(18,int(d.get("pref_min_age",me["pref_min_age"]))),min(99,int(d.get("pref_max_age",me["pref_max_age"]))),
           max(1,min(500,int(d.get("pref_max_km",me["pref_max_km"])))),str(d.get("pref_seeking",me["pref_seeking"]))[:20],
           1 if d.get("show_me",me["show_me"]) else 0,1 if d.get("notifications",me["notifications"]) else 0,
           json.dumps(d.get("a11y",json.loads(me["a11y"] or "{}")),ensure_ascii=False),me["id"]))
        c.commit(); u=c.execute("SELECT * FROM users WHERE id=?",(me["id"],)).fetchone()
        return self.send_json({"ok":True,"user":own_user(u)})
    def swipe(self,c,me,d):
        if me["status"]!="approved": return self.send_json({"error":"Seu perfil ainda está em conferência"},403)
        oid=int(d["user_id"]); kind=str(d.get("kind","like"))
        if kind not in ("like","pass","super"): return self.send_json({"error":"Ação inválida"},400)
        other=c.execute("SELECT * FROM users WHERE id=? AND status='approved'",(oid,)).fetchone()
        if not other or oid==me["id"]: return self.send_json({"error":"Pessoa não disponível"},404)
        if c.execute("SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR (blocker_id=? AND blocked_id=?)",(me["id"],oid,oid,me["id"])).fetchone():
            return self.send_json({"error":"Pessoa não disponível"},404)
        c.execute("INSERT OR REPLACE INTO swipes(from_id,to_id,kind,created_at) VALUES(?,?,?,?)",(me["id"],oid,kind,now()))
        match=None
        if kind in ("like","super"):
            back=c.execute("SELECT kind FROM swipes WHERE from_id=? AND to_id=? AND kind IN ('like','super')",(oid,me["id"])).fetchone()
            if back:
                a,b=sorted([me["id"],oid])
                c.execute("INSERT OR IGNORE INTO matches(a_id,b_id,created_at) VALUES(?,?,?)",(a,b,now()))
                match=c.execute("SELECT id FROM matches WHERE a_id=? AND b_id=?",(a,b)).fetchone()["id"]
        c.commit()
        return self.send_json({"ok":True,"match_id":match,"matched":bool(match),
          "message":"Vocês dois quiseram se conhecer! Agora podem conversar." if match else None})
    def undo(self,c,me):
        row=c.execute("SELECT * FROM swipes WHERE from_id=? ORDER BY id DESC LIMIT 1",(me["id"],)).fetchone()
        if not row: return self.send_json({"error":"Nada para desfazer"},400)
        a,b=sorted([me["id"],row["to_id"]])
        m=c.execute("SELECT id FROM matches WHERE a_id=? AND b_id=?",(a,b)).fetchone()
        if m and c.execute("SELECT COUNT(*) FROM messages WHERE match_id=?",(m["id"],)).fetchone()[0]:
            return self.send_json({"error":"Já tem conversa nesse match, não dá para desfazer"},400)
        if m: c.execute("DELETE FROM matches WHERE id=?",(m["id"],))
        c.execute("DELETE FROM swipes WHERE id=?",(row["id"],)); c.commit()
        return self.send_json({"ok":True,"message":"Desfeito. A pessoa volta para você ver."})
    def send_message(self,c,me,mid,d):
        m=self.match_of(c,me,mid)
        if not m: return self.send_json({"error":"Conversa só depois do match"},403)
        other=m["b_id"] if m["a_id"]==me["id"] else m["a_id"]
        if c.execute("SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR (blocker_id=? AND blocked_id=?)",(me["id"],other,other,me["id"])).fetchone():
            return self.send_json({"error":"Conversa encerrada"},403)
        body=str(d.get("body","")).strip()[:1000]
        if not body: return self.send_json({"error":"Escreva ou toque numa frase"},400)
        held=1 if RISKY.search(body) else 0
        cur=c.execute("INSERT INTO messages(match_id,from_id,body,kind,held,created_at) VALUES(?,?,?,?,?,?)",
                      (mid,me["id"],body,str(d.get("kind","text"))[:20],held,now())); c.commit()
        return self.send_json({"ok":True,"id":cur.lastrowid,"held":bool(held),
          "warning":"Essa mensagem foi para a moderação conferir antes de entregar. Nunca mande Pix, senha ou foto íntima." if held else None})
    def meetup(self,c,me,mid,d):
        if not self.match_of(c,me,mid): return self.send_json({"error":"Só depois do match"},403)
        if d.get("action")=="accept":
            c.execute("UPDATE meetups SET status='accepted' WHERE match_id=? AND status='proposed'",(mid,)); c.commit()
            return self.send_json({"ok":True,"message":"Encontro combinado! Lugar público e avise pessoa de confiança."})
        c.execute("INSERT INTO meetups(match_id,proposed_by,place,day,hour,created_at) VALUES(?,?,?,?,?,?)",
                  (mid,me["id"],str(d.get("place",""))[:80],str(d.get("day",""))[:20],str(d.get("hour",""))[:10],now())); c.commit()
        return self.send_json({"ok":True,"message":"Convite de encontro enviado. Lugar público, sempre."})
    def admin_post(self,c,path,d):
        if path=="/api/admin/invite":
            code="AMOR21-"+secrets.token_hex(3).upper()
            c.execute("INSERT INTO invites(code,note,created_at) VALUES(?,?,?)",(code,str(d.get("note",""))[:80],now()))
            audit(c,"admin","invite",code); c.commit(); return self.send_json({"ok":True,"code":code})
        if path=="/api/admin/user-status":
            uid=int(d["user_id"]); st=str(d["status"])
            if st not in ("approved","paused","banned","pending_moderation"): return self.send_json({"error":"Status inválido"},400)
            u=c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
            if st=="approved" and not u["guardian_ok"]: return self.send_json({"error":"Responsável ainda não autorizou"},400)
            c.execute("UPDATE users SET status=?,verified=? WHERE id=?",(st,1 if st=="approved" else u["verified"],uid))
            audit(c,"admin","user-status",f"{uid}:{st}"); c.commit(); return self.send_json({"ok":True})
        if path=="/api/admin/report-close":
            c.execute("UPDATE reports SET status='closed' WHERE id=?",(int(d["id"]),)); c.commit(); return self.send_json({"ok":True})
        if path=="/api/admin/message-release":
            c.execute("UPDATE messages SET held=0 WHERE id=?",(int(d["id"]),)); c.commit(); return self.send_json({"ok":True})
        if path=="/api/admin/outbox-sent":
            c.execute("UPDATE outbox SET sent=1 WHERE id=?",(int(d["id"]),)); c.commit(); return self.send_json({"ok":True})
        return self.send_json({"error":"Não achei"},404)

def seed_demo():
    init_db()
    demo=[("ana@demo.amor21","Ana","2000-05-10","João Pessoa","mulher",["Música","Dança","Praia"],"Adoro dançar e conversar.",-7.12,-34.86),
          ("pedro@demo.amor21","Pedro","1998-03-02","João Pessoa","homem",["Futebol","Filmes","Música"],"Gosto de futebol e filme.",-7.13,-34.87),
          ("lucia@demo.amor21","Lúcia","2002-09-21","Cabedelo","mulher",["Desenhar","Animais","Música"],"Desenho e amo cachorro.",-6.98,-34.83)]
    with db() as c:
        for email,name,birth,city,gender,interests,bio,lat,lon in demo:
            c.execute("""INSERT OR IGNORE INTO users(email,pass_hash,name,birthdate,city,gender,bio,interests,lat,lon,
              guardian_name,guardian_contact,guardian_ok,status,verified,is_demo,consent_at,created_at)
              VALUES(?,?,?,?,?,?,?,?,?,?, 'Responsável demo','demo',1,'approved',1,1,?,?)""",
              (email,hash_pw("demo1234"),name,birth,city,gender,bio,json.dumps(interests,ensure_ascii=False),lat,lon,now(),now()))
        for code in ("AMOR21-DEMO01","AMOR21-DEMO02"):
            c.execute("INSERT OR IGNORE INTO invites(code,note,created_at) VALUES(?,?,?)",(code,"convite de teste local",now()))
        c.commit()
    print("Demo: ana@demo.amor21 / pedro@demo.amor21 / lucia@demo.amor21 — senha demo1234")
    print("Convites de teste: AMOR21-DEMO01, AMOR21-DEMO02")

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--seed-demo",action="store_true"); ap.add_argument("--port",type=int,default=PORT)
    a=ap.parse_args(); init_db()
    if a.seed_demo or os.environ.get("AMOR21_SEED_DEMO")=="1": seed_demo()
    if not ADMIN_TOKEN: print("AVISO: defina AMOR21_ADMIN_TOKEN para abrir a moderação (/admin)",file=sys.stderr)
    print(f"Amor 21 WEB na porta {a.port}  (site / · app /app · moderação /admin)")
    ThreadingHTTPServer(("0.0.0.0",a.port),H).serve_forever()
