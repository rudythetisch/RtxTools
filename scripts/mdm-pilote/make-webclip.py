#!/usr/bin/env python3
"""Génère profiles/webclip-<appareil>.mobileconfig : icône « Mon temps » (portail.py) non supprimable sur l'écran d'accueil.
Usage : python3 make-webclip.py ipad_cyril"""
import plistlib, uuid, pathlib, sys, zlib, struct, math
here = pathlib.Path(__file__).resolve().parent
env = dict(l.split("=", 1) for l in (here / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
app = sys.argv[1]

def icone(n=180):  # cadran blanc sur fond violet, aiguilles à 10 h 10 (PNG sans dépendance)
    c, R = n / 2, n * 0.34
    def px(x, y):
        d = math.hypot(x - c, y - c)
        if abs(d - R) < n * 0.035: return (255, 255, 255)
        for ang, L in ((math.radians(-60), R * 0.55), (math.radians(30), R * 0.8)):
            ex, ey = c + L * math.sin(ang), c - L * math.cos(ang)
            t = max(0, min(1, ((x - c) * (ex - c) + (y - c) * (ey - c)) / (L * L)))
            if math.hypot(x - (c + t * (ex - c)), y - (c + t * (ey - c))) < n * 0.03: return (255, 255, 255)
        return (123, 63, 228)
    raw = b"".join(b"\x00" + b"".join(bytes(px(x, y)) for x in range(n)) for y in range(n))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")

clip = {
    "PayloadType": "com.apple.webClip.managed", "PayloadVersion": 1,
    "PayloadIdentifier": f"be.tixhon.mdm.webclip.{app}.clip", "PayloadUUID": str(uuid.uuid4()).upper(),
    "PayloadDisplayName": "Mon temps", "Label": "Mon temps",
    "URL": f"http://192.168.10.34:8082/{app}?k={env['PORTAIL_URL_TOKEN']}",
    "Icon": icone(), "Precomposed": True, "IsRemovable": False, "FullScreen": True,
}
p = {
    "PayloadType": "Configuration", "PayloadVersion": 1,
    "PayloadIdentifier": f"be.tixhon.mdm.webclip.{app}", "PayloadUUID": str(uuid.uuid4()).upper(),
    "PayloadDisplayName": "MDM Maison – icône Mon temps", "PayloadOrganization": "Maison Tixhon",
    "PayloadScope": "System", "PayloadContent": [clip],
}
out = here / "profiles" / f"webclip-{app}.mobileconfig"
out.write_bytes(plistlib.dumps(p)); out.chmod(0o600); print("OK", out)
