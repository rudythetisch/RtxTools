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
