#!/usr/bin/env python3
"""Sert profiles/enroll.mobileconfig sur le LAN (http://192.168.10.34:8081/enroll.mobileconfig), temporairement."""
import http.server, pathlib
f = pathlib.Path(__file__).resolve().parent / "profiles" / "enroll.mobileconfig"
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.split("?")[0].lstrip("/")
        if name not in ("enroll.mobileconfig", "enroll-supervise.mobileconfig") or not self.client_address[0].startswith("192.168.10."):
            self.send_error(404); return
        data = f.read_bytes()  # les deux noms servent le profil normal (un profil MDM ne peut pas être non retirable)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-apple-aspen-config")
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % name + '')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)
http.server.ThreadingHTTPServer(("0.0.0.0", 8081), H).serve_forever()
