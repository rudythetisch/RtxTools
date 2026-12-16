#!/usr/bin/env python3
"""Vérifie toutes les 5 min (timer systemd mdm-reconcilier) que le profil « mode réduit » de chaque appareil
correspond à l'état voulu par HA (poussé dans data/portail-etat.json) :
  voulu = mode sessions actif ET pas de session en cours.
Si le profil est présent mais n'est pas la version actuelle (PayloadUUID différent : liste d'apps modifiée par
un parent sur la page « Apps du mode réduit »), il est réinstallé (même identifiant : remplacé).
Demande ProfileList à l'appareil, installe ou retire le profil si besoin. Une commande refusée « NotNow »
(appareil verrouillé) est retirée de la file pour ne pas être rejouée plus tard au mauvais moment
(ex. installation du mode réduit en pleine session) : la vérification suivante réessaiera."""
import json, pathlib, plistlib, time, uuid, base64, urllib.request, sys
here = pathlib.Path(__file__).resolve().parent
env = dict(l.split("=", 1) for l in (here / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
import reduit  # liste des apps par enfant (page « Apps du mode réduit » du portail) et profils générés
UDIDS, IDENT = reduit.UDIDS, reduit.IDENT

def profil(app):
    """Profil mode réduit de l'appareil (data/reduit-apps.json → profiles/restrictions-reduit-<app>.mobileconfig)."""
    f = reduit.chemin_profil(app)
    return f if f.exists() else reduit.ecrire_profil(app)
QUEUE = here / "data" / "nanomdm-dbkv" / "queue"
ETAT = here / "data" / "portail-etat.json"
AUTH = "Basic " + base64.b64encode(f"nanomdm:{env['NANOMDM_API_KEY']}".encode()).decode()

def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

def item_files(udid, cu):
    return list((QUEUE / udid[:2] / udid[2:4]).glob(f"{udid}.{cu}.queueitem.*"))

def commande(udid, cmd, attente=40):
    cu = "rec-" + str(uuid.uuid4())
    body = plistlib.dumps({"Command": cmd, "CommandUUID": cu})
    req = urllib.request.Request(f"{env['NANOMDM_URL']}/v1/enqueue/{udid}", data=body, method="PUT",
                                 headers={"Authorization": AUTH})
    urllib.request.urlopen(req, timeout=15).read()
    rep = QUEUE / udid[:2] / udid[2:4] / f"{udid}.{cu}.queueitem.report"
    for _ in range(attente):
        if rep.exists():
            r = plistlib.loads(rep.read_bytes())
            if r.get("Status") == "NotNow":  # pas de rejeu différé : on retire de la file
                for f in item_files(udid, cu): f.unlink(missing_ok=True)
            return r
        time.sleep(1)
    for f in item_files(udid, cu): f.unlink(missing_ok=True)  # pas de réponse (hors ligne) : on retire aussi
    return {"Status": "PasDeReponse"}

def purger_notnow(udid, age=120):
    """Retire de la file les InstallProfile/RemoveProfile du mode réduit refusés NotNow depuis plus de 2 min (envoyés par HA ou ici)."""
    d = QUEUE / udid[:2] / udid[2:4]
    for st in d.glob(f"{udid}.*.queueitem.status"):
        if st.read_text().strip() != "NotNow" or time.time() - st.stat().st_mtime < age: continue
        cu = st.name[len(udid) + 1:-len(".queueitem.status")]
        rt = QUEUE / cu[:2] / cu[2:4] / f"{cu}.req_type"
        if rt.exists() and rt.read_text().strip() in ("InstallProfile", "RemoveProfile") and concerne_reduit(cu):
            for f in item_files(udid, cu): f.unlink(missing_ok=True)
            log("commande NotNow périmée retirée de la file :", cu)

def concerne_reduit(cu):
    """Vrai si la commande installe ou retire le profil mode réduit. Les autres profils (restrictions de base,
    icône Mon temps…) refusés NotNow restent en file : l'appareil les reprendra une fois déverrouillé (2026-12-05)."""
    raw = QUEUE / cu[:2] / cu[2:4] / f"{cu}.raw"
    try:
        c = plistlib.loads(raw.read_bytes()).get("Command", {})
    except Exception:
        return False
    return c.get("Identifier") == IDENT or IDENT.encode() in (c.get("Payload") or b"")

def main():
    for udid in UDIDS.values(): purger_notnow(udid)
    etat = json.loads(ETAT.read_text()) if ETAT.exists() else {}
    for app, udid in UDIDS.items():
        e = etat.get(app)
        if not e or time.time() - e.get("ts", 0) > 20 * 60:
            log(app, "état HA absent ou trop ancien, rien à faire"); continue
        voulu = e.get("actif") == "on" and e.get("session") != "on"
        r = commande(udid, {"RequestType": "ProfileList"})
        if r.get("Status") != "Acknowledged":
            log(app, "ProfileList :", r.get("Status")); continue
        installes = [p for p in r.get("ProfileList", []) if p.get("PayloadIdentifier") == IDENT]
        present = bool(installes)
        a_jour = present and installes[0].get("PayloadUUID") == reduit.uuid_profil(app)
        if voulu == present and (a_jour or not voulu):
            continue
        if voulu:
            r = commande(udid, {"RequestType": "InstallProfile", "Payload": profil(app).read_bytes()})
        else:
            r = commande(udid, {"RequestType": "RemoveProfile", "Identifier": IDENT})
        quoi = ("mise à jour" if present else "installation") if voulu else "retrait"
        log(app, quoi, "du mode réduit (écart corrigé) :", r.get("Status"))

if __name__ == "__main__":
    try: main()
    except Exception as ex: log("erreur :", ex); sys.exit(1)
