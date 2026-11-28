#!/usr/bin/env python3
"""Envoie une commande MDM à NanoMDM et attend la réponse.
Usage : mdmcmd.py <udid> '<json de la commande>' [--profile fichier.mobileconfig]
Ex.   : mdmcmd.py UDID '{"RequestType":"DeviceInformation","Queries":["OSVersion"]}'
        mdmcmd.py UDID '{"RequestType":"InstallProfile"}' --profile profiles/restrictions-base.mobileconfig
        mdmcmd.py UDID '{"RequestType":"RemoveProfile","Identifier":"be.tixhon.mdm.restrictions.base"}'"""
import json, sys, uuid, plistlib, pathlib, time, base64, urllib.request
here = pathlib.Path(__file__).resolve().parent
env = dict(l.split("=", 1) for l in (here / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
udid, cmd = sys.argv[1], json.loads(sys.argv[2])
if "--profile" in sys.argv:
    cmd["Payload"] = (here / sys.argv[sys.argv.index("--profile") + 1]).read_bytes()
cu = str(uuid.uuid4())
body = plistlib.dumps({"Command": cmd, "CommandUUID": cu})
req = urllib.request.Request(f"{env['NANOMDM_URL']}/v1/enqueue/{udid}", data=body, method="PUT")
req.add_header("Authorization", "Basic " + base64.b64encode(f"nanomdm:{env['NANOMDM_API_KEY']}".encode()).decode())
print(urllib.request.urlopen(req, timeout=15).read().decode().replace("\n", " "))
rep = here / "data/nanomdm-dbkv/queue" / udid[:2] / udid[2:4] / f"{udid}.{cu}.queueitem.report"
for _ in range(30):
    if rep.exists():
        r = plistlib.loads(rep.read_bytes()); r.pop("UDID", None); r.pop("CommandUUID", None)
        print(json.dumps(r, default=str, ensure_ascii=False)[:3000]); break
    time.sleep(1)
else:
    print("pas de réponse en 30 s (appareil éteint/hors ligne ? la commande reste en file)")
