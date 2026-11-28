#!/usr/bin/env python3
"""Portail « Mon temps » : petite page LAN ouverte par l'icône (Web Clip) posée par le MDM sur l'appareil.
- GET  /<appareil>?k=<PORTAIL_URL_TOKEN>            page : temps restant + bouton Commencer/Arrêter
- POST /<appareil>/basculer?k=<PORTAIL_URL_TOKEN>    appelle le webhook HA (HA_WEBHOOK_BASCULER), puis revient à la page
- POST /etat  (en-tête X-Cle: <PORTAIL_CLE_HA>)      HA pousse {appareil, restant, session, actif} à chaque changement
Aucun jeton HA ici : HA pousse l'état, la page déclenche un webhook local."""
import http.server, json, pathlib, html, urllib.request, urllib.parse, time, hmac
here = pathlib.Path(__file__).resolve().parent
env = dict(l.split("=", 1) for l in (here / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
TOKEN, CLE, WEBHOOK = env["PORTAIL_URL_TOKEN"], env["PORTAIL_CLE_HA"], env["HA_WEBHOOK_BASCULER"]
APPAREILS = {"ipad_cyril": "Cyril"}
ETAT_F = here / "data" / "portail-etat.json"
etat = json.loads(ETAT_F.read_text()) if ETAT_F.exists() else {}

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta http-equiv="refresh" content="20">
<title>Mon temps</title><style>
body{{margin:0;font-family:-apple-system,system-ui,sans-serif;background:#f4f1fb;color:#2d2340;
display:flex;min-height:100vh;align-items:center;justify-content:center;text-align:center}}
.c{{padding:32px;max-width:560px;width:100%}} h1{{font-size:26px;font-weight:600;margin:0 0 8px}}
.t{{font-size:84px;font-weight:700;margin:12px 0;color:{couleur}}} .s{{font-size:22px;margin:0 0 36px;color:#5b4f73}}
button{{font-size:34px;font-weight:700;border:0;border-radius:28px;padding:28px 0;width:100%;color:#fff;background:{bouton}}}
button:disabled{{background:#b9b2c7}} .m{{margin-top:22px;font-size:15px;color:#8a80a0}}</style></head>
<body><div class="c"><h1>Bonjour {nom} !</h1><div class="t">{restant}</div><p class="s">{texte}</p>
<form method="post" action="/{app}/basculer?k={k}"><button {dis}>{libelle}</button></form>
<div class="m">{maj}</div></div></body></html>"""

def page(app):
    e = etat.get(app, {})
    r, ses, actif = int(e.get("restant", 0) or 0), e.get("session") == "on", e.get("actif") == "on"
    if not e:
        texte, lib, dis = "Connexion à la maison…", "Commencer", "disabled"
    elif ses and r <= 5:
        texte, lib, dis = f"⚠️ Plus que {r} minute{'s' if r > 1 else ''} ! Termine ce que tu fais.", "Arrêter", ""
    elif ses:
        texte, lib, dis = "Session en cours : le temps est décompté.", "Arrêter", ""
    elif r <= 0:
        texte, lib, dis = "Plus de temps pour aujourd'hui.", "Commencer", "disabled"
    else:
        texte, lib, dis = "Appuie sur Commencer pour utiliser ton iPad.", "Commencer", ""
    if e and not actif and not ses:
        texte = "Pas de limite en ce moment."
    maj = time.strftime("Mis à jour à %H:%M", time.localtime(e["ts"])) if e.get("ts") else ""
    return PAGE.format(nom=html.escape(APPAREILS[app]), restant=f"{r // 60} h {r % 60:02d}", texte=texte,
                       libelle=lib, dis=dis, app=app, k=TOKEN, maj=maj,
                       couleur=("#e65100" if r <= 5 else "#7b3fe4") if ses else ("#c62828" if r <= 0 else "#2e7d32"),
                       bouton="#c62828" if ses else "#2e7d32").encode()

class H(http.server.BaseHTTPRequestHandler):
    def _ok_token(self, q): return hmac.compare_digest(q.get("k", [""])[0], TOKEN)
    def _send(self, code, body=b"", ctype="text/html; charset=utf-8", loc=None):
        self.send_response(code)
        if loc: self.send_header("Location", loc)
        self.send_header("Content-Type", ctype); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); app = u.path.strip("/"); q = urllib.parse.parse_qs(u.query)
        if app in APPAREILS and self._ok_token(q): return self._send(200, page(app))
        self._send(404, b"introuvable")
    def do_POST(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        n = int(self.headers.get("Content-Length", 0) or 0); data = self.rfile.read(n) if n else b""
        if u.path == "/etat":
            if not hmac.compare_digest(self.headers.get("X-Cle", ""), CLE): return self._send(403, b"refus")
            d = json.loads(data or b"{}"); app = d.get("appareil")
            if app in APPAREILS:
                etat[app] = {"restant": d.get("restant"), "session": d.get("session"), "actif": d.get("actif"), "ts": time.time()}
                ETAT_F.write_text(json.dumps(etat))
            return self._send(200, b"ok", "text/plain")
        parts = u.path.strip("/").split("/")
        if len(parts) == 2 and parts[0] in APPAREILS and parts[1] == "basculer" and self._ok_token(q):
            req = urllib.request.Request(WEBHOOK, data=json.dumps({"appareil": parts[0]}).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            try: urllib.request.urlopen(req, timeout=10).read()
            except Exception as ex: print("webhook HA en échec:", ex, flush=True)
            time.sleep(2)  # laisse HA traiter et repousser l'état
            return self._send(303, b"", loc=f"/{parts[0]}?k={TOKEN}")
        self._send(404, b"introuvable")
    def log_message(self, fmt, *a):
        print(self.address_string(), fmt % a, flush=True)

http.server.ThreadingHTTPServer(("0.0.0.0", 8082), H).serve_forever()
