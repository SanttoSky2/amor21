#!/usr/bin/env python3
"""Teste de ponta a ponta: convite → cadastro 18+ → responsável → moderação
→ descobrir → match real → conversa → filtro de risco → denúncia/bloqueio."""
import json, os, subprocess, sys, tempfile, time, urllib.request, urllib.error
from pathlib import Path
BASE = Path(__file__).resolve().parent.parent
PORT = 8791; URL = f"http://127.0.0.1:{PORT}"
def req(path, method="GET", data=None, token=None, admin=False):
    r = urllib.request.Request(URL+path, method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type":"application/json",
                 **({"Authorization":"Bearer "+token} if token else {}),
                 **({"X-Admin-Token":"teste-admin"} if admin else {})})
    try:
        with urllib.request.urlopen(r) as resp: return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
def ok(cond, msg):
    print(("✓ " if cond else "✗ FALHOU: ")+msg)
    if not cond: sys.exit(1)
tmp = tempfile.mkdtemp()
env = {**os.environ, "AMOR21_DB": f"{tmp}/teste.db", "AMOR21_ADMIN_TOKEN": "teste-admin"}
p = subprocess.Popen([sys.executable, str(BASE/"server.py"), "--seed-demo", "--port", str(PORT)],
                     env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    for _ in range(50):
        try:
            s,_ = req("/api/health"); break
        except Exception: time.sleep(0.2)
    ok(s==200, "servidor sobe e responde /api/health")
    # menor de idade é barrado; sem convite também
    base = dict(name="Teste", email="t@teste.br", password="senha1234", city="João Pessoa",
                guardian_name="Mãe", guardian_contact="83999990000", consent=True, interests=["Música"])
    s,j = req("/api/register","POST",{**base,"birthdate":"2015-01-01","invite":"AMOR21-DEMO01"})
    ok(s==403, "menor de 18 é barrado")
    s,j = req("/api/register","POST",{**base,"birthdate":"2000-01-01","invite":"NAO-EXISTE"})
    ok(s==403, "sem convite válido não cadastra (começo fechado)")
    s,j = req("/api/register","POST",{**base,"birthdate":"2000-01-01","invite":"AMOR21-DEMO01"})
    ok(s==200 and j["status"]=="pending_guardian", "cadastro entra esperando responsável")
    s,j = req("/api/login","POST",{"email":"t@teste.br","password":"senha1234"}); tok=j["token"]
    s,j = req("/api/discover",token=tok); ok(j["cards"]==[], "sem autorização/moderação não vê ninguém")
    # código do responsável sai na caixa de saída da moderação
    s,q = req("/api/admin/queue",admin=True)
    code = q["outbox"][0]["body"].rsplit(": ",1)[1].strip()
    s,j = req("/api/guardian/confirm","POST",{"code":"000000"},tok); ok(s==403,"código errado é recusado")
    s,j = req("/api/guardian/confirm","POST",{"code":code},tok)
    ok(j["status"]=="pending_moderation","responsável autoriza → espera moderação")
    s,q = req("/api/admin/queue",admin=True); uid=q["users"][0]["id"]
    s,j = req("/api/admin/user-status","POST",{"user_id":uid,"status":"approved"},admin=True)
    ok(s==200,"moderação aprova")
    s,j = req("/api/discover",token=tok); ok(len(j["cards"])>=2,"aprovado descobre pessoas reais do banco")
    ana=[c for c in j["cards"] if c["name"]=="Ana"][0]
    ok("Música" in ana["common"],"gosto em comum destacado")
    # conversa antes do match é proibida
    s,j2 = req("/api/login","POST",{"email":"ana@demo.amor21","password":"demo1234"}); tok_ana=j2["token"]
    s,j = req("/api/swipe","POST",{"user_id":ana["id"],"kind":"like"},tok)
    ok(not j["matched"],"um lado só não dá match")
    s,j = req("/api/matches",token=tok); ok(j["matches"]==[],"sem aceite mútuo, sem conversa")
    # Ana curte de volta → match real
    s,j = req("/api/discover",token=tok_ana)
    eu=[c for c in j["cards"] if c["name"]=="Teste"][0]
    s,j = req("/api/swipe","POST",{"user_id":eu["id"],"kind":"super"},tok_ana)
    ok(j["matched"],"aceite mútuo dá MATCH real"); mid=j["match_id"]
    s,j = req(f"/api/matches/{mid}/messages","POST",{"body":"Oi! 💛"},tok); ok(s==200,"conversa abre após match")
    s,j = req(f"/api/matches/{mid}/messages","POST",{"body":"me manda um pix"},tok)
    ok(j["held"],"pedido de Pix é segurado para moderação")
    s,j = req(f"/api/matches/{mid}/messages",token=tok_ana)
    ok(all("pix" not in m["body"] for m in j["messages"]),"mensagem de risco não chega ao outro lado")
    # desfazer, denúncia, bloqueio, encontro
    s,j = req("/api/swipe/undo","POST",{},tok_ana); ok(s==400,"não desfaz match com conversa")
    s,j = req(f"/api/matches/{mid}/meetup","POST",{"place":"Praça","day":"2026-12-28","hour":"15:00"},tok)
    ok(s==200,"encontro seguro proposto")
    s,j = req("/api/report","POST",{"user_id":ana["id"],"reason":"teste"},tok); ok(s==200,"denúncia registrada")
    s,j = req("/api/block","POST",{"user_id":ana["id"]},tok); ok(s==200,"bloqueio funciona")
    s,j = req("/api/matches",token=tok); ok(j["matches"]==[],"bloqueado some dos matches")
    print("\nTODOS OS TESTES PASSARAM ❤️21")
finally:
    p.terminate()
