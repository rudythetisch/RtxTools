#!/usr/bin/env python3
"""Mode réduit (entre les sessions de temps d'écran) : liste des apps autorisées PAR ENFANT, modifiable par
un parent depuis la page « Apps du mode réduit » du portail (portail.py, /parents), sans repasser par le code.

- data/reduit-apps.json : {appareil: {bundle_id: nom affiché}} = apps autorisées en mode réduit.
  Créé au premier lancement avec la liste historique (AUTORISEES_REDUIT + extras d'Elias, choix du 2026-12-06).
- profiles/restrictions-reduit-<appareil>.mobileconfig : profil généré pour chaque appareil, toujours avec le même
  identifiant be.tixhon.mdm.restrictions.reduit (l'installer remplace l'ancien). Son PayloadUUID est dérivé du
  contenu : reconcilier.py voit qu'un appareil a une ancienne version (ProfileList) et la remplace.
- data/apps-<appareil>.json : dernière liste des apps installées (InstalledApplicationList), pour les cases à cocher.
Usage en ligne de commande : python3 reduit.py   → (re)génère les profils de tous les appareils."""
import json, pathlib, plistlib, uuid, base64, time, urllib.request, threading

here = pathlib.Path(__file__).resolve().parent
DATA, PROFILES = here / "data", here / "profiles"
IDENT = "be.tixhon.mdm.restrictions.reduit"
PORTAIL_URL = "http://192.168.10.34:8082/"
UDIDS = {"ipad_cyril": "c13bcaeb74adfff09b2bead35a27d64591aed05f",
         "iphone_tristan": "00008020-0010784C2690003A",
         "iphone_elias": "00008120-0005444E36F3C01E"}
PRENOMS = {"ipad_cyril": "Cyril", "iphone_tristan": "Tristan", "iphone_elias": "Elias"}

# Toujours autorisées (cases grisées sur la page) : sans elles, l'icône « Mon temps » disparaît (iOS la masque si
# Safari ou les Web Clips sont interdits) et l'enfant ne reçoit plus les rappels HA.
TOUJOURS = {"com.apple.webapp": "Icône « Mon temps »", "com.apple.mobilesafari": "Safari (portail seulement)",
            "io.robbie.HomeAssistant": "Home Assistant"}
# Liste historique (make-restrictions.py, 2026-11-28), point de départ de chaque enfant
AUTORISEES_REDUIT = {
    "com.apple.Preferences": "Réglages", "com.apple.mobiletimer": "Horloge", "com.apple.camera": "Appareil photo",
    "com.apple.mobileslideshow": "Photos", "com.apple.MobileSMS": "Messages", "com.apple.facetime": "FaceTime",
    "com.apple.Music": "Musique", "com.apple.weather": "Météo", "com.apple.findmy": "Localiser",
    "com.apple.mobilephone": "Téléphone", **TOUJOURS,
}
EN_PLUS_INITIAL = {"iphone_elias": {"com.8bit.bitwarden": "Bitwarden", "com.jbl.oneapp": "JBL One"}}
# Apps Apple proposées sur la page (les apps Apple n'apparaissent pas dans InstalledApplicationList).
# Celles masquées par les restrictions de base restent invisibles même cochées : inutile de les proposer.
APPLE = {
    **{b: n for b, n in AUTORISEES_REDUIT.items() if b not in TOUJOURS},
    "com.apple.MobileAddressBook": "Contacts", "com.apple.Maps": "Plans", "com.apple.calculator": "Calculatrice",
    "com.apple.AppStore": "App Store", "com.apple.Health": "Santé", "com.apple.Passbook": "Wallet",
    "com.apple.Fitness": "Forme",
}
CONF_F = DATA / "reduit-apps.json"
_verrou = threading.Lock()

def charger():
    """Config {appareil: {bundle: nom}} ; créée avec la liste historique si absente."""
    if CONF_F.exists():
        conf = json.loads(CONF_F.read_text())
    else:
        conf = {a: dict(AUTORISEES_REDUIT) | EN_PLUS_INITIAL.get(a, {}) for a in UDIDS}
    for a in UDIDS:
        conf.setdefault(a, dict(AUTORISEES_REDUIT))
        conf[a].update(TOUJOURS)
    return conf

def enregistrer(app, autorisees):
    """Remplace la liste d'un appareil ({bundle: nom}), régénère son profil. Retourne le chemin du profil."""
    with _verrou:
        conf = charger()
        conf[app] = dict(autorisees) | TOUJOURS
        DATA.mkdir(exist_ok=True)
        tmp = CONF_F.with_suffix(".tmp"); tmp.write_text(json.dumps(conf, ensure_ascii=False, indent=1)); tmp.replace(CONF_F)
        return ecrire_profil(app, conf)

def profil(autorisees):
    """Profil mode réduit (restrictions + filtre web limité au portail). UUID dérivés du contenu."""
    ids = sorted(set(autorisees) | set(TOUJOURS))
    graine = "|".join(ids)
    u = lambda s: str(uuid.uuid5(uuid.NAMESPACE_URL, f"{IDENT}/{s}/{graine}")).upper()
    r = {"PayloadType": "com.apple.applicationaccess", "PayloadVersion": 1,
         "PayloadIdentifier": IDENT + ".applicationaccess", "PayloadUUID": u("aa"),
         "PayloadDisplayName": "Mode réduit", "whitelistedAppBundleIDs": ids}
    filtre = {  # en mode réduit, Safari / les icônes web n'ouvrent que le portail « Mon temps »
        "PayloadType": "com.apple.webcontent-filter", "PayloadVersion": 1,
        "PayloadIdentifier": IDENT + ".webfilter", "PayloadUUID": u("wf"),
        "PayloadDisplayName": "Mode réduit : sites autorisés",
        "FilterType": "BuiltIn", "AutoFilterEnabled": False,
        "WhitelistedBookmarks": [{"URL": PORTAIL_URL, "Title": "Mon temps"}]}
    return {"PayloadType": "Configuration", "PayloadVersion": 1, "PayloadIdentifier": IDENT, "PayloadUUID": u("p"),
            "PayloadDisplayName": "MDM Maison – mode réduit", "PayloadOrganization": "Maison Tixhon",
            "PayloadDescription": "Hors session de temps d'écran : seules quelques apps choisies restent disponibles.",
            "PayloadScope": "System", "PayloadContent": [r, filtre]}

def chemin_profil(app): return PROFILES / f"restrictions-reduit-{app}.mobileconfig"

def ecrire_profil(app, conf=None):
    conf = conf or charger()
    out = chemin_profil(app); PROFILES.mkdir(exist_ok=True)
    out.write_bytes(plistlib.dumps(profil(conf[app])))
    return out

def uuid_profil(app):
    """PayloadUUID du profil voulu pour l'appareil (généré si absent)."""
    f = chemin_profil(app)
    if not f.exists(): ecrire_profil(app)
    return plistlib.loads(f.read_bytes())["PayloadUUID"]

# --- Commandes MDM (même mécanisme que mdmcmd.py / reconcilier.py) ---
def _env():
    return dict(l.split("=", 1) for l in (here / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))

def envoyer(udid, cmd):
    """Met une commande en file NanoMDM (sans attendre l'appareil). Retourne le CommandUUID."""
    env = _env(); cu = "par-" + str(uuid.uuid4())
    req = urllib.request.Request(f"{env['NANOMDM_URL']}/v1/enqueue/{udid}", method="PUT",
                                 data=plistlib.dumps({"Command": cmd, "CommandUUID": cu}),
                                 headers={"Authorization": "Basic " + base64.b64encode(
                                     f"nanomdm:{env['NANOMDM_API_KEY']}".encode()).decode()})
    urllib.request.urlopen(req, timeout=15).read()
    return cu

def installer(app):
    """Installe (ou remplace) le mode réduit de l'appareil avec sa liste actuelle."""
    f = chemin_profil(app)
    if not f.exists(): ecrire_profil(app)
    return envoyer(UDIDS[app], {"RequestType": "InstallProfile", "Payload": f.read_bytes()})

def retirer(app): return envoyer(UDIDS[app], {"RequestType": "RemoveProfile", "Identifier": IDENT})

def rapport(udid, cu, attente=30):
    rep = DATA / "nanomdm-dbkv" / "queue" / udid[:2] / udid[2:4] / f"{udid}.{cu}.queueitem.report"
    for _ in range(attente):
        if rep.exists(): return plistlib.loads(rep.read_bytes())
        time.sleep(1)
    return None

def actualiser_apps(app):
    """Demande la liste des apps installées à l'appareil et la garde dans data/apps-<app>.json.
    Retourne True si l'appareil a répondu."""
    udid = UDIDS[app]
    r = rapport(udid, envoyer(udid, {"RequestType": "InstalledApplicationList"}))
    if not r or r.get("Status") != "Acknowledged": return False
    apps = {a["Identifier"]: (a.get("Name") or a["Identifier"]) for a in r.get("InstalledApplicationList", [])
            if a.get("Identifier") and not a["Identifier"].startswith("com.apple.")}
    (DATA / f"apps-{app}.json").write_text(json.dumps({"ts": time.time(), "apps": apps}, ensure_ascii=False))
    return True

def apps_installees(app):
    f = DATA / f"apps-{app}.json"
    return json.loads(f.read_text()) if f.exists() else {"ts": 0, "apps": {}}

if __name__ == "__main__":
    conf = charger()
    if not CONF_F.exists():
        DATA.mkdir(exist_ok=True); CONF_F.write_text(json.dumps(conf, ensure_ascii=False, indent=1))
        print("OK", CONF_F, "créé (liste historique)")
    for a in UDIDS:
        print("OK", a, ecrire_profil(a, conf), len(conf[a]), "apps autorisées")
