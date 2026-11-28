#!/usr/bin/env python3
"""Génère profiles/enroll.mobileconfig (SCEP + MDM) à partir de .env. Usage : python3 make-enroll-profile.py"""
import os, plistlib, uuid, pathlib
here = pathlib.Path(__file__).resolve().parent
env = {}
for line in (here / ".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1); env[k.strip()] = v.strip()
host, topic, challenge = env["MDM_HOST"], env["PUSH_TOPIC"], env["SCEP_CHALLENGE"]
assert topic and challenge, "PUSH_TOPIC et SCEP_CHALLENGE doivent être remplis"
scep_uuid, mdm_uuid, top_uuid = (str(uuid.uuid4()).upper() for _ in range(3))
scep = {
    "PayloadType": "com.apple.security.scep", "PayloadVersion": 1,
    "PayloadIdentifier": "be.tixhon.mdm.scep", "PayloadUUID": scep_uuid,
    "PayloadDisplayName": "Identité de l'appareil (SCEP)",
    "PayloadContent": {
        "URL": f"https://{host}/scep", "Name": "MDM Maison", "Challenge": challenge,
        "Keysize": 2048, "Key Type": "RSA", "Key Usage": 5,
        "Subject": [[["O", "MDM Maison"]], [["CN", "MDM Identity"]]],
    },
}
mdm = {
    "PayloadType": "com.apple.mdm", "PayloadVersion": 1,
    "PayloadIdentifier": "be.tixhon.mdm.mdm", "PayloadUUID": mdm_uuid,
    "PayloadDisplayName": "Gestion de l'appareil (MDM Maison)",
    "ServerURL": f"https://{host}/mdm", "Topic": topic,
    "IdentityCertificateUUID": scep_uuid, "AccessRights": 8191,
    "SignMessage": True, "CheckOutWhenRemoved": True,
    "ServerCapabilities": ["com.apple.mdm.per-user-connections"],
}
profile = {
    "PayloadType": "Configuration", "PayloadVersion": 1,
    "PayloadIdentifier": "be.tixhon.mdm.enroll", "PayloadUUID": top_uuid,
    "PayloadDisplayName": "MDM Maison", "PayloadOrganization": "Maison Tixhon",
    "PayloadDescription": "Inscription au MDM local de la maison (verrouillage à distance).",
    "PayloadScope": "System", "PayloadContent": [scep, mdm],
}
out = here / "profiles" / "enroll.mobileconfig"
out.write_bytes(plistlib.dumps(profile))
os.chmod(out, 0o600)
print(f"OK {out}")
