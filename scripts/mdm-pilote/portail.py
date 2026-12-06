#!/usr/bin/env python3
"""Portail « Mon temps » : petite page LAN ouverte par l'icône (Web Clip) posée par le MDM sur l'appareil.
- GET  /<appareil>?k=<PORTAIL_URL_TOKEN>            page : temps restant + bouton Commencer/Arrêter
- POST /<appareil>/basculer?k=<PORTAIL_URL_TOKEN>    appelle le webhook HA (HA_WEBHOOK_BASCULER), puis revient à la page
- POST /<appareil>/demander?k=<PORTAIL_URL_TOKEN>    demande de temps (sans durée : le parent choisit) → webhook HA (HA_WEBHOOK_DEMANDE)
- POST /etat  (en-tête X-Cle: <PORTAIL_CLE_HA>)      HA pousse {appareil, restant, session, actif} à chaque changement
- POST /<appareil>/annuler?k=<PORTAIL_URL_TOKEN>     annule la demande en attente → webhook HA {appareil, annuler: true}
  « Demander » n'est actif que s'il reste moins de 30 min. Anti-appuis multiples : boutons grisés dès le 1er appui (JS),
  verrou par appareil, Commencer/Arrêter ignoré tant que HA n'a pas confirmé (15 s max), Demander/Annuler : 3 s.
- POST /reponse (en-tête X-Cle)                      HA pousse la réponse du parent {appareil, statut: accordee|refusee, minutes}
Aucun jeton HA ici : HA pousse l'état, la page déclenche un webhook local."""
import http.server, json, pathlib, html, urllib.request, urllib.parse, time, hmac, threading
here = pathlib.Path(__file__).resolve().parent
env = dict(l.split("=", 1) for l in (here / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
TOKEN, CLE, WEBHOOK = env["PORTAIL_URL_TOKEN"], env["PORTAIL_CLE_HA"], env["HA_WEBHOOK_BASCULER"]
WEBHOOK_DEMANDE = env.get("HA_WEBHOOK_DEMANDE", "")  # vide : bouton « Demander » masqué
APPAREILS = {"ipad_cyril": "Cyril", "iphone_tristan": "Tristan", "iphone_elias": "Elias"}  # prénom affiché
TYPES = {"ipad_cyril": "iPad", "iphone_tristan": "iPhone", "iphone_elias": "iPhone"}  # « utiliser ton iPad / iPhone »
ETAT_F = here / "data" / "portail-etat.json"
etat = json.loads(ETAT_F.read_text()) if ETAT_F.exists() else {}
# Demandes de temps : une seule en attente à la fois, 30 s de pause après un refus (choix de Rudy, 2026-11-28)
PAUSE_APRES_REFUS, EXPIRATION, AFFICHAGE_REPONSE = 30, 30 * 60, 30 * 60
DEMANDES_F = here / "data" / "portail-demandes.json"
demandes = json.loads(DEMANDES_F.read_text()) if DEMANDES_F.exists() else {}
# « Demander du temps » actif seulement s'il reste moins de 30 min (choix de Rudy, 2026-12-06)
SEUIL_DEMANDE = 30
# Anti-appuis multiples (2026-12-06) : un verrou par appareil (ThreadingHTTPServer traite les requêtes en
# parallèle), Commencer/Arrêter ignoré pendant ATTENTE_BASCULE s ou jusqu'à ce que HA pousse le nouvel état,
# Demander/Annuler ignorés pendant ANTI_REBOND s après le dernier appui.
ATTENTE_BASCULE, ANTI_REBOND = 15, 3
verrous = {a: threading.Lock() for a in APPAREILS}
bascules = {}      # appareil -> {"ts", "session"} : bascule envoyée à HA, en attente du nouvel état
derniere_demande = {}  # appareil -> ts du dernier appui Demander/Annuler

def bascule_en_cours(app):
    b = bascules.get(app)
    return bool(b) and time.time() - b["ts"] < ATTENTE_BASCULE and etat.get(app, {}).get("session") == b["session"]

def rebond_demande(app): return time.time() - derniere_demande.get(app, 0) < ANTI_REBOND

def _jour(): return time.strftime("%Y-%m-%d")

def demande(app):
    """État de la demande de l'appareil, compteur du jour remis à zéro si besoin, attente expirée après 30 min."""
    d = demandes.setdefault(app, {})
    if d.get("jour") != _jour():
        d.update(jour=_jour(), nb=0)
    if d.get("statut") == "attente" and time.time() - d.get("ts", 0) > EXPIRATION:
        d.update(statut="expiree", ts_reponse=time.time())
    return d

def sauver_demandes(): DEMANDES_F.write_text(json.dumps(demandes))

def bloc_demande(app, actif):
    """HTML sous le bouton principal : boutons +15/+30/+60 ou état de la demande."""
    if not WEBHOOK_DEMANDE or not actif:
        return ""
    d, now = demande(app), time.time()
    restant = int(etat.get(app, {}).get("restant", 0) or 0)
    rep_recente = now - d.get("ts_reponse", 0) < AFFICHAGE_REPONSE
    st, m = d.get("statut"), d.get("minutes", 0)
    if st == "attente":
        return ('<p class="d">⏳ Demande envoyée. On attend la réponse…</p>'
                f'<form class="r" method="post" action="/{app}/annuler?k={TOKEN}">'
                f'<button class="p a"{" disabled" if rebond_demande(app) else ""}>Annuler ma demande</button></form>')
    msg = ""
    if st == "accordee" and rep_recente:
        msg = f'<p class="d ok">✅ Demande acceptée : +{m} min !</p>'
    elif st == "refusee" and rep_recente:
        msg = '<p class="d ko">❌ Demande refusée.</p>'
        if now - d["ts_reponse"] < PAUSE_APRES_REFUS:
            return msg
    elif st == "expiree" and rep_recente:
        msg = '<p class="d">Pas de réponse pour l\'instant. Tu peux redemander.</p>'
    if restant >= SEUIL_DEMANDE:
        return (msg + '<div class="r"><button class="p" disabled>🙋 Demander du temps</button></div>'
                f'<p class="m">Possible quand il reste moins de {SEUIL_DEMANDE} min.</p>')
    dis = " disabled" if rebond_demande(app) else ""
    return (msg + f'<form class="r" method="post" action="/{app}/demander?k={TOKEN}">'
            f'<button class="p"{dis}>🙋 Demander du temps</button></form>')

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta http-equiv="refresh" content="{refresh}">
<title>Mon temps</title><style>
body{{margin:0;font-family:-apple-system,system-ui,sans-serif;background:#f4f1fb;color:#2d2340;
display:flex;min-height:100vh;align-items:center;justify-content:center;text-align:center}}
.c{{padding:32px;max-width:560px;width:100%}} h1{{font-size:26px;font-weight:600;margin:0 0 8px}}
.t{{font-size:84px;font-weight:700;margin:12px 0;color:{couleur}}} .s{{font-size:22px;margin:0 0 36px;color:#5b4f73}}
button{{font-size:34px;font-weight:700;border:0;border-radius:28px;padding:28px 0;width:100%;color:#fff;background:{bouton}}}
button:disabled{{background:#b9b2c7}} .m{{margin-top:22px;font-size:15px;color:#8a80a0}}
.d{{font-size:18px;margin:26px 0 10px;color:#5b4f73}} .ok{{color:#2e7d32}} .ko{{color:#c62828}}
.r{{margin-top:26px}} .a{{background:#8a80a0}} .p{{font-size:24px;padding:18px 0;border-radius:20px;background:#7b3fe4}}</style></head>
<body><div class="c"><h1>Bonjour {nom} !</h1><div class="t">{restant}</div><p class="s">{texte}</p>
<form method="post" action="/{app}/basculer?k={k}"><button {dis}>{libelle}</button></form>
{demande}<div class="m">{maj}</div></div>
<script>/* un seul envoi : tous les boutons grisés dès le premier appui, le temps que la page revienne */
var envoye=false;document.addEventListener('submit',function(e){{if(envoye){{e.preventDefault();return}}envoye=true;
setTimeout(function(){{document.querySelectorAll('button').forEach(function(b){{b.disabled=true}})}},0)}});
window.addEventListener('pageshow',function(){{envoye=false}});</script></body></html>"""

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
        texte, lib, dis = f"Appuie sur Commencer pour utiliser ton {TYPES.get(app, 'appareil')}.", "Commencer", ""
    if e and not actif and not ses:
        texte = "Pas de limite en ce moment."
    attente = bascule_en_cours(app)
    if attente:
        lib, dis = "Un instant…", "disabled"
    maj = time.strftime("Mis à jour à %H:%M", time.localtime(e["ts"])) if e.get("ts") else ""
    regles = []  # rappel discret des garde-fous (réglables dans HA)
    if e and actif:
        ina, pla = int(e.get("inactivite") or 0), int(e.get("plafond") or 0)
        if ina: regles.append(f"la session s'arrête après {ina} min sans activité")
        if pla: regles.append(f"{pla // 60} h maximum par session" if pla % 60 == 0 else f"{pla} min maximum par session")
    if regles:
        r1 = regles[0][0].upper() + regles[0][1:]
        maj = html.escape(" · ".join([r1] + regles[1:]) + ".") + ("<br>" + maj if maj else "")
    return PAGE.format(nom=html.escape(APPAREILS[app]), restant=f"{r // 60} h {r % 60:02d}", texte=texte,
                       libelle=lib, dis=dis, app=app, k=TOKEN, maj=maj, demande=bloc_demande(app, bool(e) and actif),
                       couleur=("#e65100" if r <= 5 else "#7b3fe4") if ses else ("#c62828" if r <= 0 else "#2e7d32"),
                       bouton="#c62828" if ses else "#2e7d32",
                       refresh=3 if attente or rebond_demande(app) else 20).encode()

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
                etat[app] = {"restant": d.get("restant"), "session": d.get("session"), "actif": d.get("actif"),
                            "inactivite": d.get("inactivite"), "plafond": d.get("plafond"), "ts": time.time()}
                ETAT_F.write_text(json.dumps(etat))
            return self._send(200, b"ok", "text/plain")
        if u.path == "/reponse":
            if not hmac.compare_digest(self.headers.get("X-Cle", ""), CLE): return self._send(403, b"refus")
            r = json.loads(data or b"{}"); app = r.get("appareil")
            if app in APPAREILS and r.get("statut") in ("accordee", "refusee"):
                d = demande(app)
                d.update(statut=r["statut"], ts_reponse=time.time())
                if r.get("minutes"): d["minutes"] = int(r["minutes"])
                sauver_demandes()
            return self._send(200, b"ok", "text/plain")
        parts = u.path.strip("/").split("/")
        if len(parts) == 2 and parts[0] in APPAREILS and parts[1] == "basculer" and self._ok_token(q):
            app = parts[0]
            if not verrous[app].acquire(blocking=False):  # double appui pendant le traitement : ignoré
                return self._send(303, b"", loc=f"/{app}?k={TOKEN}")
            try:
                if bascule_en_cours(app):  # HA n'a pas encore confirmé la bascule précédente : ignoré
                    return self._send(303, b"", loc=f"/{app}?k={TOKEN}")
                bascules[app] = {"ts": time.time(), "session": etat.get(app, {}).get("session")}
                req = urllib.request.Request(WEBHOOK, data=json.dumps({"appareil": app}).encode(), method="POST",
                                             headers={"Content-Type": "application/json"})
                try: urllib.request.urlopen(req, timeout=10).read()
                except Exception as ex:
                    print("webhook HA en échec:", ex, flush=True)
                    bascules.pop(app, None)
                time.sleep(2)  # laisse HA traiter et repousser l'état
            finally:
                verrous[app].release()
            return self._send(303, b"", loc=f"/{app}?k={TOKEN}")
        if len(parts) == 2 and parts[0] in APPAREILS and parts[1] == "demander" and self._ok_token(q) and WEBHOOK_DEMANDE:
            app = parts[0]
            if not verrous[app].acquire(blocking=False):
                return self._send(303, b"", loc=f"/{app}?k={TOKEN}")
            try: self._demander(app)
            finally: verrous[app].release()
            return self._send(303, b"", loc=f"/{app}?k={TOKEN}")
        if len(parts) == 2 and parts[0] in APPAREILS and parts[1] == "annuler" and self._ok_token(q) and WEBHOOK_DEMANDE:
            app = parts[0]
            if not verrous[app].acquire(blocking=False):
                return self._send(303, b"", loc=f"/{app}?k={TOKEN}")
            try: self._annuler(app)
            finally: verrous[app].release()
            return self._send(303, b"", loc=f"/{app}?k={TOKEN}")
        self._send(404, b"introuvable")
    def _demander(self, app):
        d, now = demande(app), time.time()
        e = etat.get(app, {})
        libre = (d.get("statut") != "attente" and not rebond_demande(app)
                 and int(e.get("restant", 0) or 0) < SEUIL_DEMANDE
                 and not (d.get("statut") == "refusee" and now - d.get("ts_reponse", 0) < PAUSE_APRES_REFUS))
        if libre and e.get("actif") == "on":
            derniere_demande[app] = now
            req = urllib.request.Request(WEBHOOK_DEMANDE, data=json.dumps({"appareil": app}).encode(),
                                         method="POST", headers={"Content-Type": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=10).read()
                d.update(statut="attente", minutes=0, ts=now, nb=d.get("nb", 0) + 1)
                sauver_demandes()
            except Exception as ex: print("webhook HA (demande) en échec:", ex, flush=True)
    def _annuler(self, app):
        d = demande(app)
        if d.get("statut") == "attente" and not rebond_demande(app):
            derniere_demande[app] = time.time()
            req = urllib.request.Request(WEBHOOK_DEMANDE, data=json.dumps({"appareil": app, "annuler": True}).encode(),
                                         method="POST", headers={"Content-Type": "application/json"})
            try: urllib.request.urlopen(req, timeout=10).read()
            except Exception as ex: print("webhook HA (annulation) en échec:", ex, flush=True)
            d.update(statut="annulee", ts_reponse=time.time())  # bouton « Demander » de retour (après 3 s)
            sauver_demandes()
    def log_message(self, fmt, *a):
        print(self.address_string(), fmt % a, flush=True)

http.server.ThreadingHTTPServer(("0.0.0.0", 8082), H).serve_forever()
