#!/usr/bin/env python3
"""Génère profiles/restrictions-base.mobileconfig : apps Apple masquées + protections (appareil supervisé)."""
import plistlib, uuid, pathlib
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
r = {
    "PayloadType": "com.apple.applicationaccess", "PayloadVersion": 1,
    "PayloadIdentifier": "be.tixhon.mdm.restrictions.base.applicationaccess", "PayloadUUID": str(uuid.uuid4()).upper(),
    "PayloadDisplayName": "Restrictions de base",
    "blacklistedAppBundleIDs": sorted(MASQUEES.values()),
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
out = here / "profiles" / "restrictions-base.mobileconfig"
out.write_bytes(plistlib.dumps(p)); print("OK", out, len(MASQUEES), "apps masquées")

# --- Mode réduit (entre les sessions de temps d'écran) : seules ces apps restent visibles ---
AUTORISEES_REDUIT = {
    "Réglages": "com.apple.Preferences", "Horloge": "com.apple.mobiletimer", "Appareil photo": "com.apple.camera",
    "Photos": "com.apple.mobileslideshow", "Messages": "com.apple.MobileSMS", "FaceTime": "com.apple.facetime",
    "Musique": "com.apple.Music", "Météo": "com.apple.weather", "Localiser": "com.apple.findmy",
    "Téléphone": "com.apple.mobilephone", "Home Assistant": "io.robbie.HomeAssistant",
    "Web Clips (icône Mon temps)": "com.apple.webapp",
    # Safari autorisé mais limité au portail par le filtre web ci-dessous (sinon l icône Mon temps est masquée)
    "Safari (portail seulement)": "com.apple.mobilesafari",
}
r2 = {
    "PayloadType": "com.apple.applicationaccess", "PayloadVersion": 1,
    "PayloadIdentifier": "be.tixhon.mdm.restrictions.reduit.applicationaccess", "PayloadUUID": str(uuid.uuid4()).upper(),
    "PayloadDisplayName": "Mode réduit",
    "whitelistedAppBundleIDs": sorted(AUTORISEES_REDUIT.values()),
}
filtre = {  # en mode réduit, Safari / les icônes web n ouvrent que le portail « Mon temps »
    "PayloadType": "com.apple.webcontent-filter", "PayloadVersion": 1,
    "PayloadIdentifier": "be.tixhon.mdm.restrictions.reduit.webfilter", "PayloadUUID": str(uuid.uuid4()).upper(),
    "PayloadDisplayName": "Mode réduit : sites autorisés",
    "FilterType": "BuiltIn", "AutoFilterEnabled": False,
    "WhitelistedBookmarks": [{"URL": "http://192.168.10.34:8082/", "Title": "Mon temps"}],
}
p2 = {
    "PayloadType": "Configuration", "PayloadVersion": 1,
    "PayloadIdentifier": "be.tixhon.mdm.restrictions.reduit", "PayloadUUID": str(uuid.uuid4()).upper(),
    "PayloadDisplayName": "MDM Maison – mode réduit", "PayloadOrganization": "Maison Tixhon",
    "PayloadDescription": "Hors session de temps d'écran : seules quelques apps essentielles restent disponibles.",
    "PayloadScope": "System", "PayloadContent": [r2, filtre],
}
out2 = here / "profiles" / "restrictions-reduit.mobileconfig"
out2.write_bytes(plistlib.dumps(p2)); print("OK", out2, len(AUTORISEES_REDUIT), "apps autorisées")
