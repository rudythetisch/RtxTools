#!/usr/bin/env python3
"""Génère les restrictions de base par appareil (apps Apple masquées + protections, appareil supervisé)
et régénère le profil « mode réduit » de chaque appareil (liste par enfant : reduit.py, data/reduit-apps.json).
Usage : python3 make-restrictions.py            → tous les appareils
        python3 make-restrictions.py iphone_tristan → cet appareil seulement
Fichiers : profiles/restrictions-base.mobileconfig (iPad de Cyril, nom historique),
           profiles/restrictions-base-<appareil>.mobileconfig (autres appareils),
           profiles/restrictions-reduit-<appareil>.mobileconfig (mode réduit de l'appareil, voir reduit.py)."""
import plistlib, uuid, pathlib, sys
here = pathlib.Path(__file__).resolve().parent
MASQUEES = {  # nom → bundle id (apps Apple masquées)
    "Livres": "com.apple.iBooks", "Podcasts": "com.apple.podcasts", "Maison": "com.apple.Home",
    "Mail": "com.apple.mobilemail", "Rappels": "com.apple.reminders", "Notes": "com.apple.mobilenotes",
    "Plans": "com.apple.Maps", "Bourse": "com.apple.stocks", "Traduire": "com.apple.Translate",
    "Mesures": "com.apple.measure", "Dictaphone": "com.apple.VoiceMemos", "Loupe": "com.apple.Magnifier",
    "Astuces": "com.apple.tips", "Freeform": "com.apple.freeform", "Raccourcis": "com.apple.shortcuts",
    "Calendrier": "com.apple.mobilecal", "Contacts": "com.apple.MobileAddressBook",
    "iTunes Store": "com.apple.MobileStore", "Apple TV": "com.apple.tv", "Fichiers": "com.apple.DocumentsApp",
    "Pages": "com.apple.Pages", "Numbers": "com.apple.Numbers", "Keynote": "com.apple.Keynote",
    "GarageBand": "com.apple.mobilegarageband", "iMovie": "com.apple.iMovie", "Clips": "com.apple.clips",
    "Photo Booth": "com.apple.Photo-Booth",
}
# Par appareil : apps de MASQUEES qui restent visibles, nom du fichier généré, et en option :
#   masquees_en_plus : autres apps masquées (nom → bundle id), en plus de MASQUEES
#   (les apps du mode réduit ne sont plus ici : page « Apps du mode réduit » du portail, depuis le 2026-12-16)
APPAREILS = {
    "ipad_cyril": {"visibles": [], "fichier": "restrictions-base.mobileconfig"},
    # iPhone de Tristan (2026-12-05) : Contacts et Plans utiles sur un téléphone
    "iphone_tristan": {"visibles": ["Contacts", "Plans"], "fichier": "restrictions-base-iphone_tristan.mobileconfig"},
    # iPhone d'Elias (2026-12-06, choix de Rudy) : Bitwarden et JBL One gardés (aussi en mode réduit, voir reduit.py) ;
    # SumUp masquée (pas désinstallée)
    "iphone_elias": {"visibles": ["Contacts", "Plans"], "fichier": "restrictions-base-iphone_elias.mobileconfig",
                     "masquees_en_plus": {"SumUp Business": "com.sumup.merchant"}},
}

def profil_base(visibles, en_plus=None):
    masquees = {n: b for n, b in MASQUEES.items() if n not in visibles} | (en_plus or {})
    r = {
        "PayloadType": "com.apple.applicationaccess", "PayloadVersion": 1,
        "PayloadIdentifier": "be.tixhon.mdm.restrictions.base.applicationaccess", "PayloadUUID": str(uuid.uuid4()).upper(),
        "PayloadDisplayName": "Restrictions de base",
        "blacklistedAppBundleIDs": sorted(masquees.values()),
        "allowEraseContentAndSettings": False,
        "allowUIConfigurationProfileInstallation": False,
    }
    p = {
        "PayloadType": "Configuration", "PayloadVersion": 1,
        "PayloadIdentifier": "be.tixhon.mdm.restrictions.base", "PayloadUUID": str(uuid.uuid4()).upper(),
        "PayloadDisplayName": "MDM Maison – restrictions de base", "PayloadOrganization": "Maison Tixhon",
        "PayloadDescription": "Apps Apple inutiles masquées, effacement et installation de profils interdits.",
        "PayloadScope": "System", "PayloadContent": [r],
    }
    return p, len(masquees)

choix = sys.argv[1:] or list(APPAREILS)
for app in choix:
    if app not in APPAREILS: sys.exit(f"appareil inconnu : {app} (connus : {', '.join(APPAREILS)})")
    p, n = profil_base(APPAREILS[app]["visibles"], APPAREILS[app].get("masquees_en_plus"))
    out = here / "profiles" / APPAREILS[app]["fichier"]
    out.write_bytes(plistlib.dumps(p)); print("OK", app, out, n, "apps masquées")

# --- Mode réduit (entre les sessions) : liste PAR ENFANT dans data/reduit-apps.json, modifiable par les parents
# sur la page « Apps du mode réduit » du portail (/parents). Voir reduit.py. Ici : simple régénération des profils.
import reduit
conf = reduit.charger()
for app in choix:
    print("OK", app, reduit.ecrire_profil(app, conf), len(conf[app]), "apps autorisées en mode réduit")
